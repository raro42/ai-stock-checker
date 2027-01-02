#!/usr/bin/env bash
# Live HTTP smoke for the paper desk. Exit 0 only if every route returns 200
# and key payloads include expected fields. Run after desk/backend changes.
# FinRobot / portfolio AI / xang1234: HTTP 200 on /health alone cannot hide
# ledger damage, thin trades/holdings, last-known LLM, Debate unavailable,
# thin realized, or Book live RR thin that healthcheck/watchdog/Connections already speak via
# openbb_health_honesty (watch quiet + xang1234 #909 history-gap ≠ no-change).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
BASE="${DESK_BASE_URL:-http://127.0.0.1:7779}"
fail=0

check() {
  local path="$1" expect="${2:-}"
  local code body
  body="$(mktemp)"
  code="$(curl -sS -o "$body" -w "%{http_code}" --max-time 20 "${BASE}${path}" || echo "000")"
  if [[ "$code" != "200" ]]; then
    echo "FAIL ${path} → HTTP ${code}"
    fail=1
  elif [[ -n "$expect" ]] && ! grep -q -- "$expect" "$body"; then
    echo "FAIL ${path} → missing '${expect}'"
    fail=1
  else
    echo "OK   ${path} (${code})"
  fi
  rm -f "$body"
}

echo "smoke desk @ ${BASE}"
# /health: HTTP + honesty (peer to healthcheck / watchdog / Connections).
_health_body="$(mktemp)"
_health_code="$(curl -sS -o "$_health_body" -w "%{http_code}" --max-time 20 "${BASE}/health" || echo "000")"
if [[ "$_health_code" == "200" ]]; then
  echo "OK   /health (${_health_code})"
  while IFS= read -r _hline; do
    [[ -z "${_hline}" ]] && continue
    case "${_hline}" in
      FAIL\ *)
        echo "FAIL ${_hline#FAIL }"
        fail=1
        ;;
      WARN\ *)
        echo "WARN ${_hline#WARN }"
        ;;
    esac
  done < <(
    python3 -m stock_checker.openbb_health_honesty <"$_health_body" 2>/dev/null || true
  )
else
  echo "FAIL /health → HTTP ${_health_code}"
  # Legacy fallback: root may still answer when /health is down.
  check "/" ""
fi
rm -f "$_health_body"
check "/desk" "Overview"
check "/desk" "Listed funds"
check "/desk" "Crypto leaders"
check "/desk" "Stock breakouts"
check "/desk" "Ranked recs plus"
check "/desk" "live scan"
check "/desk" "cycle "
check "/desk" "this pass"
check "/desk" "overview-live-rr"
# Mode A #4: signed shared desk account pin (legacy root ≠ named desk).
check "/desk" "desk "
check "/desk/api/leaderboard" "shared_desk"
check "/desk/charts" "Charts"
check "/desk/charts" "listed-fund sleeves"
check "/desk/charts" "charts-live-rr"
check "/desk/charts" "charts-promote-ab-h"
check "/desk/charts" "promote-ab-glance"
check "/desk/charts" "charts-learn-h"
check "/desk/charts" "book-learn-glance"
check "/desk/charts" "charts-book-risk-h"
check "/desk/charts" "book-risk-glance"
check "/desk/static/charts.js" "section.book-risk-glance"
check "/desk/charts" "charts-conc-h"
check "/desk/charts" "concentration-glance"
check "/desk/static/charts.js" "section.concentration-glance"
check "/desk/charts" "charts-size-h"
check "/desk/charts" "next-buy-glance"
check "/desk/static/charts.js" "section.next-buy-glance"
check "/desk/static/charts.js" "section.stuck-capital-glance"
_stuck_ready="$(curl -sS --max-time 20 "${BASE}/desk/api" | python3 -c "import sys,json; g=json.load(sys.stdin).get('stuck_capital_glance') or {}; print('1' if g.get('ready') is True else '0')" || echo 0)"
if [[ "${_stuck_ready}" == "1" ]]; then
  check "/desk/charts" "charts-stuck-h"
  check "/desk/charts" "stuck-capital-glance"
fi
check "/desk/static/charts.js" "section.min-hold-lock-glance"
_hold_ready="$(curl -sS --max-time 20 "${BASE}/desk/api" | python3 -c "import sys,json; g=json.load(sys.stdin).get('min_hold_lock_glance') or {}; print('1' if g.get('ready') is True else '0')" || echo 0)"
if [[ "${_hold_ready}" == "1" ]]; then
  check "/desk/charts" "charts-min-hold-lock-h"
  check "/desk/charts" "min-hold-lock-glance"
fi
check "/desk/static/charts.js" "section.postmortem-glance"
_post_ready="$(curl -sS --max-time 20 "${BASE}/desk/api" | python3 -c "import sys,json; g=json.load(sys.stdin).get('postmortem_glance') or {}; print('1' if g.get('ready') is True else '0')" || echo 0)"
if [[ "${_post_ready}" == "1" ]]; then
  check "/desk/charts" "charts-post-h"
  check "/desk/charts" "postmortem-glance"
fi
check "/desk/static/charts.js" "section.breadth-glance"
_breadth_ready="$(curl -sS --max-time 20 "${BASE}/desk/api" | python3 -c "import sys,json; g=json.load(sys.stdin).get('breadth_glance') or {}; print('1' if g.get('ready') is True else '0')" || echo 0)"
if [[ "${_breadth_ready}" == "1" ]]; then
  check "/desk/charts" "charts-breadth-h"
  check "/desk/charts" "breadth-glance"
fi
check "/desk/static/charts.js" "p.scan-fresh"
_fresh_ready="$(curl -sS --max-time 20 "${BASE}/desk/api" | python3 -c "import sys,json; g=json.load(sys.stdin).get('scan_freshness') or {}; print('1' if g.get('ready') is True else '0')" || echo 0)"
if [[ "${_fresh_ready}" == "1" ]]; then
  check "/desk/charts" "scan-fresh"
  check "/desk" "scan-fresh"
fi
check "/desk/static/charts.js" "p.scan-coverage"
_cov_line="$(curl -sS --max-time 20 "${BASE}/desk/api/charts" | python3 -c "import sys,json; print((json.load(sys.stdin).get('scan_report_coverage') or '').strip())" || true)"
if [[ -n "${_cov_line}" ]]; then
  check "/desk/charts" "scan-coverage"
  check "/desk/charts" "${_cov_line}"
  check "/desk" "scan-coverage"
  check "/desk" "${_cov_line}"
fi
check "/desk/static/charts.js" "section.screener-counts-glance"
_counts_core="$(curl -sS --max-time 20 "${BASE}/desk/api" | python3 -c "import sys,json; c=json.load(sys.stdin).get('screener_counts') or {}; core=c.get('weight_core') if isinstance(c.get('weight_core'), str) else ''; lean=c.get('weight_lean') if isinstance(c.get('weight_lean'), str) else ''; print(core if (core and core != 'row slots') or lean else '')" || true)"
if [[ -n "${_counts_core}" ]]; then
  check "/desk/charts" "charts-screener-counts-h"
  check "/desk/charts" "screener-counts-glance"
  check "/desk/charts" "${_counts_core}"
  check "/desk/screener" "${_counts_core}"
  check "/desk" "overview-screener-counts-h"
  check "/desk" "screener-counts-glance"
  check "/desk" "${_counts_core}"
fi
check "/desk/static/charts.js" "section.universe-discovery-glance"
_universe_ready="$(curl -sS --max-time 20 "${BASE}/desk/api" | python3 -c "import sys,json; g=json.load(sys.stdin).get('universe_discovery_glance') or {}; print('1' if g.get('ready') is True else '0')" || echo 0)"
if [[ "${_universe_ready}" == "1" ]]; then
  check "/desk/charts" "charts-universe-h"
  check "/desk/charts" "universe-discovery-glance"
  check "/desk" "universe-discovery-glance"
fi
check "/desk/static/charts.js" "section.atr-display-glance"
_atr_ready="$(curl -sS --max-time 20 "${BASE}/desk/api" | python3 -c "import sys,json; g=json.load(sys.stdin).get('atr_display_glance') or {}; print('1' if g.get('ready') is True else '0')" || echo 0)"
if [[ "${_atr_ready}" == "1" ]]; then
  check "/desk/charts" "charts-atr-h"
  check "/desk/charts" "atr-display-glance"
  check "/desk" "atr-display-glance"
fi
check "/desk/static/charts.js" "section.entry-slots-glance"
_slots_ready="$(curl -sS --max-time 20 "${BASE}/desk/api" | python3 -c "import sys,json; g=json.load(sys.stdin).get('entry_slots_glance') or {}; print('1' if g.get('ready') is True else '0')" || echo 0)"
if [[ "${_slots_ready}" == "1" ]]; then
  check "/desk/charts" "charts-entry-slots-h"
  check "/desk/charts" "entry-slots-glance"
  check "/desk" "entry-slots-glance"
fi
check "/desk/static/charts.js" "section.promote-contract-glance"
_promote_ready="$(curl -sS --max-time 20 "${BASE}/desk/api" | python3 -c "import sys,json; g=json.load(sys.stdin).get('promote_contract_glance') or {}; print('1' if g.get('ready') is True else '0')" || echo 0)"
if [[ "${_promote_ready}" == "1" ]]; then
  check "/desk/charts" "charts-promote-contract-h"
  check "/desk/charts" "promote-contract-glance"
  check "/desk" "promote-contract-glance"
fi
check "/desk/static/charts.js" "section.gate-roles-glance"
_roles_ready="$(curl -sS --max-time 20 "${BASE}/desk/api" | python3 -c "import sys,json; g=json.load(sys.stdin).get('gate_roles_glance') or {}; print('1' if g.get('ready') is True else '0')" || echo 0)"
if [[ "${_roles_ready}" == "1" ]]; then
  check "/desk/charts" "charts-gate-roles-h"
  check "/desk/charts" "gate-roles-glance"
  check "/desk" "gate-roles-glance"
fi
check "/desk/static/charts.js" "section.gate-params-glance"
_params_ready="$(curl -sS --max-time 20 "${BASE}/desk/api" | python3 -c "import sys,json; g=json.load(sys.stdin).get('gate_params_glance') or {}; print('1' if g.get('ready') is True else '0')" || echo 0)"
if [[ "${_params_ready}" == "1" ]]; then
  check "/desk/charts" "charts-gate-params-h"
  check "/desk/charts" "gate-params-glance"
  check "/desk" "gate-params-glance"
fi
check "/desk/static/charts.js" "section.book-limits-glance"
_limits_ready="$(curl -sS --max-time 20 "${BASE}/desk/api" | python3 -c "import sys,json; g=json.load(sys.stdin).get('book_limits_glance') or {}; print('1' if g.get('ready') is True else '0')" || echo 0)"
if [[ "${_limits_ready}" == "1" ]]; then
  check "/desk/charts" "charts-book-limits-h"
  check "/desk/charts" "book-limits-glance"
  check "/desk" "book-limits-glance"
fi
check "/desk/static/charts.js" "section.rebuy-cooldown-glance"
_rebuy_ready="$(curl -sS --max-time 20 "${BASE}/desk/api" | python3 -c "import sys,json; g=json.load(sys.stdin).get('rebuy_cooldown_glance') or {}; print('1' if g.get('ready') is True else '0')" || echo 0)"
if [[ "${_rebuy_ready}" == "1" ]]; then
  check "/desk/charts" "charts-rebuy-h"
  check "/desk/charts" "rebuy-cooldown-glance"
  check "/desk" "rebuy-cooldown-glance"
fi
check "/desk/static/charts.js" "section.daily-loss-glance"
_day_loss_ready="$(curl -sS --max-time 20 "${BASE}/desk/api" | python3 -c "import sys,json; g=json.load(sys.stdin).get('daily_loss_glance') or {}; print('1' if g.get('ready') is True else '0')" || echo 0)"
if [[ "${_day_loss_ready}" == "1" ]]; then
  check "/desk/charts" "charts-day-loss-h"
  check "/desk/charts" "daily-loss-glance"
  check "/desk" "daily-loss-glance"
fi
check "/desk/static/charts.js" "section.listed-fund-overlap-glance"
_funds_ready="$(curl -sS --max-time 20 "${BASE}/desk/api" | python3 -c "import sys,json; g=json.load(sys.stdin).get('listed_fund_overlap_glance') or {}; print('1' if g.get('ready') is True else '0')" || echo 0)"
if [[ "${_funds_ready}" == "1" ]]; then
  check "/desk/charts" "charts-funds-h"
  check "/desk/charts" "listed-fund-overlap-glance"
  check "/desk" "listed-fund-overlap-glance"
fi
check "/desk/static/charts.js" "section.post-sl-cooldown-glance"
_post_sl_ready="$(curl -sS --max-time 20 "${BASE}/desk/api" | python3 -c "import sys,json; g=json.load(sys.stdin).get('post_sl_cooldown_glance') or {}; print('1' if g.get('ready') is True else '0')" || echo 0)"
if [[ "${_post_sl_ready}" == "1" ]]; then
  check "/desk/charts" "charts-post-sl-h"
  check "/desk/charts" "post-sl-cooldown-glance"
  check "/desk" "post-sl-cooldown-glance"
fi
check "/desk/static/charts.js" "section.loop-cadence-glance"
_cadence_ready="$(curl -sS --max-time 20 "${BASE}/desk/api" | python3 -c "import sys,json; g=json.load(sys.stdin).get('loop_cadence_glance') or {}; print('1' if g.get('ready') is True else '0')" || echo 0)"
if [[ "${_cadence_ready}" == "1" ]]; then
  check "/desk/charts" "charts-loop-cadence-h"
  check "/desk/charts" "loop-cadence-glance"
  check "/desk" "loop-cadence-glance"
fi
check "/desk/static/charts.js" "section.improve-tick-glance"
_improve_ready="$(curl -sS --max-time 20 "${BASE}/desk/api" | python3 -c "import sys,json; g=json.load(sys.stdin).get('improve_tick_glance') or {}; print('1' if g.get('ready') is True else '0')" || echo 0)"
if [[ "${_improve_ready}" == "1" ]]; then
  check "/desk/charts" "charts-improve-tick-h"
  check "/desk/charts" "improve-tick-glance"
  check "/desk" "improve-tick-glance"
fi
check "/desk/static/charts.js" "section.fee-allowance-glance"
_allowance_ready="$(curl -sS --max-time 20 "${BASE}/desk/api" | python3 -c "import sys,json; g=json.load(sys.stdin).get('fee_allowance_glance') or {}; print('1' if g.get('ready') is True else '0')" || echo 0)"
if [[ "${_allowance_ready}" == "1" ]]; then
  check "/desk/charts" "charts-fee-allowance-h"
  check "/desk/charts" "fee-allowance-glance"
  check "/desk" "fee-allowance-glance"
fi
check "/desk/static/charts.js" "section.fee-burn-glance"
_burn_ready="$(curl -sS --max-time 20 "${BASE}/desk/api" | python3 -c "import sys,json; g=json.load(sys.stdin).get('fee_burn_glance') or {}; print('1' if g.get('ready') is True else '0')" || echo 0)"
if [[ "${_burn_ready}" == "1" ]]; then
  check "/desk/charts" "charts-fee-burn-h"
  check "/desk/charts" "fee-burn-glance"
  check "/desk" "fee-burn-glance"
fi
check "/desk/static/charts.js" "section.crypto-policy-glance"
_crypto_ready="$(curl -sS --max-time 20 "${BASE}/desk/api" | python3 -c "import sys,json; g=json.load(sys.stdin).get('crypto_policy_glance') or {}; print('1' if g.get('ready') is True else '0')" || echo 0)"
if [[ "${_crypto_ready}" == "1" ]]; then
  check "/desk/charts" "charts-crypto-h"
  check "/desk/charts" "crypto-policy-glance"
  check "/desk" "crypto-policy-glance"
fi
check "/desk/static/charts.js" "section.exit-policy-glance"
_exit_ready="$(curl -sS --max-time 20 "${BASE}/desk/api" | python3 -c "import sys,json; g=json.load(sys.stdin).get('exit_policy_glance') or {}; print('1' if g.get('ready') is True else '0')" || echo 0)"
if [[ "${_exit_ready}" == "1" ]]; then
  check "/desk/charts" "charts-exit-h"
  check "/desk/charts" "exit-policy-glance"
  check "/desk" "exit-policy-glance"
fi
check "/desk/static/charts.js" "section.earnings-blackout-glance"
_earn_ready="$(curl -sS --max-time 20 "${BASE}/desk/api" | python3 -c "import sys,json; g=json.load(sys.stdin).get('earnings_blackout_glance') or {}; print('1' if g.get('ready') is True else '0')" || echo 0)"
if [[ "${_earn_ready}" == "1" ]]; then
  check "/desk/charts" "charts-earnings-h"
  check "/desk/charts" "earnings-blackout-glance"
  check "/desk" "earnings-blackout-glance"
fi
check "/desk/static/charts.js" "section.ai-mode-glance"
_ai_ready="$(curl -sS --max-time 20 "${BASE}/desk/api" | python3 -c "import sys,json; g=json.load(sys.stdin).get('ai_mode_glance') or {}; print('1' if g.get('ready') is True else '0')" || echo 0)"
if [[ "${_ai_ready}" == "1" ]]; then
  check "/desk/charts" "charts-ai-h"
  check "/desk/charts" "ai-mode-glance"
  check "/desk" "ai-mode-glance"
fi
check "/desk/static/charts.js" "section.ai-roles-glance"
_roles_ready="$(curl -sS --max-time 20 "${BASE}/desk/api" | python3 -c "import sys,json; g=json.load(sys.stdin).get('ai_roles_glance') or {}; print('1' if g.get('ready') is True else '0')" || echo 0)"
if [[ "${_roles_ready}" == "1" ]]; then
  check "/desk/charts" "charts-ai-roles-h"
  check "/desk/charts" "ai-roles-glance"
  check "/desk" "ai-roles-glance"
fi
check "/desk/static/charts.js" "section.laya-glance"
_laya_ready="$(curl -sS --max-time 20 "${BASE}/desk/api" | python3 -c "import sys,json; g=json.load(sys.stdin).get('laya_glance') or {}; print('1' if g.get('ready') is True else '0')" || echo 0)"
if [[ "${_laya_ready}" == "1" ]]; then
  check "/desk/charts" "charts-laya-h"
  check "/desk/charts" "laya-glance"
  check "/desk" "laya-glance"
fi
check "/desk/static/charts.js" "section.ai-debate-glance"
_debate_ready="$(curl -sS --max-time 20 "${BASE}/desk/api" | python3 -c "import sys,json; g=json.load(sys.stdin).get('ai_debate_glance') or {}; print('1' if g.get('ready') is True else '0')" || echo 0)"
if [[ "${_debate_ready}" == "1" ]]; then
  check "/desk/charts" "charts-ai-debate-h"
  check "/desk/charts" "ai-debate-glance"
  check "/desk" "ai-debate-glance"
fi
check "/desk/static/charts.js" "section.ai-validate-scope-glance"
_scope_ready="$(curl -sS --max-time 20 "${BASE}/desk/api" | python3 -c "import sys,json; g=json.load(sys.stdin).get('ai_validate_scope_glance') or {}; print('1' if g.get('ready') is True else '0')" || echo 0)"
if [[ "${_scope_ready}" == "1" ]]; then
  check "/desk/charts" "charts-ai-scope-h"
  check "/desk/charts" "ai-validate-scope-glance"
  check "/desk" "ai-validate-scope-glance"
fi
check "/desk/static/charts.js" "section.soft-allow-glance"
_soft_ready="$(curl -sS --max-time 20 "${BASE}/desk/api" | python3 -c "import sys,json; g=json.load(sys.stdin).get('soft_allow_glance') or {}; print('1' if g.get('ready') is True else '0')" || echo 0)"
if [[ "${_soft_ready}" == "1" ]]; then
  check "/desk/charts" "charts-soft-allow-h"
  check "/desk/charts" "soft-allow-glance"
  check "/desk" "soft-allow-glance"
fi
check "/desk/static/charts.js" "section.entry-gates-glance"
_gates_ready="$(curl -sS --max-time 20 "${BASE}/desk/api" | python3 -c "import sys,json; g=json.load(sys.stdin).get('entry_gates_glance') or {}; print('1' if g.get('ready') is True else '0')" || echo 0)"
if [[ "${_gates_ready}" == "1" ]]; then
  check "/desk/charts" "charts-gates-h"
  check "/desk/charts" "entry-gates-glance"
  check "/desk" "entry-gates-glance"
fi
check "/desk/static/charts.js" "section.book-posture-glance"
_posture_ready="$(curl -sS --max-time 20 "${BASE}/desk/api" | python3 -c "import sys,json; g=json.load(sys.stdin).get('book_posture_glance') or {}; print('1' if g.get('ready') is True else '0')" || echo 0)"
if [[ "${_posture_ready}" == "1" ]]; then
  check "/desk/charts" "charts-book-posture-h"
  check "/desk/charts" "book-posture-glance"
  check "/desk" "book-posture-glance"
fi
check "/desk/static/charts.js" "section.pretrade-glance"
_pretrade_ready="$(curl -sS --max-time 20 "${BASE}/desk/api" | python3 -c "import sys,json; g=json.load(sys.stdin).get('pretrade_glance') or {}; print('1' if g.get('ready') is True else '0')" || echo 0)"
if [[ "${_pretrade_ready}" == "1" ]]; then
  check "/desk/charts" "charts-pretrade-h"
  check "/desk/charts" "pretrade-glance"
  check "/desk/book" "pretrade-glance"
fi
check "/desk/static/charts.js" "section.ledger-health-glance"
_ledger_ready="$(curl -sS --max-time 20 "${BASE}/desk/api" | python3 -c "import sys,json; g=json.load(sys.stdin).get('ledger_health') or {}; print('1' if g.get('ready') is True else '0')" || echo 0)"
if [[ "${_ledger_ready}" == "1" ]]; then
  check "/desk/charts" "charts-ledger-h"
  check "/desk/charts" "ledger-health-glance"
  check "/desk" "ledger-health-glance"
fi
check "/desk/static/charts.js" "section.mark-coverage-glance"
_marks_ready="$(curl -sS --max-time 20 "${BASE}/desk/api" | python3 -c "import sys,json; g=json.load(sys.stdin).get('mark_coverage') or {}; print('1' if g.get('ready') is True else '0')" || echo 0)"
if [[ "${_marks_ready}" == "1" ]]; then
  check "/desk/charts" "charts-marks-h"
  check "/desk/charts" "mark-coverage-glance"
  check "/desk/screener" "mark-coverage-glance"
  check "/desk" "overview-marks-h"
  check "/desk" "mark-coverage-glance"
  check "/desk/book" "book-marks-h"
  check "/desk/book" "mark-coverage-glance"
fi
check "/desk/static/charts.js" "section.price-bars-glance"
_bars_ready="$(curl -sS --max-time 30 "${BASE}/desk/api/charts" | python3 -c "import sys,json; g=json.load(sys.stdin).get('price_bars_glance') or {}; print('1' if g.get('ready') is True else '0')" || echo 0)"
if [[ "${_bars_ready}" == "1" ]]; then
  check "/desk/charts" "charts-price-bars-h"
  check "/desk/charts" "price-bars-glance"
  check "/desk" "overview-price-bars-h"
  check "/desk" "price-bars-glance"
fi
check "/desk/api/charts" "scan_report_coverage"
check "/desk/static/charts.js" "renderLiveRrGlance"
check "/desk/api/charts" "book_learn_glance"
check "/desk/static/charts.js" "renderBookLearnGlance"
check "/desk/static/charts.js" "fmtChartUnsignedEuro"
check "/desk/static/charts.js" "fmtChartAxisEuro"
check "/desk/book" "live scan"
check "/desk/book" "cycle "
check "/desk/book" "book-live-rr"
check "/desk/screener" "Screener"
check "/desk/screener" "Listed funds"
check "/desk/screener" "Crypto leaders"
check "/desk/screener" "Stock breakouts"
check "/desk/screener" "live scan"
check "/desk/screener" "cycle "
check "/desk/screener" "this pass"
check "/desk/screener" "Book learning"
check "/desk/screener" "screener-live-rr"
check "/desk/breadth" "Cycle progress"
check "/desk/breadth" "Book learning"
check "/desk/breadth" "this pass"
check "/desk/breadth" "breadth-live-rr"
# Older archives rewrite heading + session; Coverage must sit in the report body.
scan_day="$(date -u +%F)"
check "/desk/scan-log/${scan_day}" "Coverage:"
check "/desk/scan-log/${scan_day}" "Book learning"
check "/desk/scan-log/${scan_day}" "scan-log-live-rr"
check "/desk" "Book learning"
# Paper scan lasts are EUR. Leftover `$ 47,220` / `€4.722e+04` hid the book unit.
_scan_log_body="$(mktemp)"
_scan_log_code="$(curl -sS -o "$_scan_log_body" -w "%{http_code}" --max-time 20 "${BASE}/desk/scan-log/${scan_day}" || echo "000")"
if [[ "$_scan_log_code" == "200" ]] && grep -q '€' "$_scan_log_body" && ! grep -qE '\$[[:space:]]+[0-9]' "$_scan_log_body"; then
  echo "OK   /desk/scan-log/${scan_day} EUR lasts"
else
  echo "FAIL /desk/scan-log/${scan_day} → leftover dollar scan lasts"
  fail=1
fi
rm -f "$_scan_log_body"
_opp_md="$(mktemp)"
_opp_code="$(curl -sS -o "$_opp_md" -w "%{http_code}" --max-time 20 "${BASE}/opportunities_markdown" || echo "000")"
if [[ "$_opp_code" == "200" ]] && grep -q '€' "$_opp_md" && ! grep -qE '\$[[:space:]]+[0-9]' "$_opp_md"; then
  echo "OK   /opportunities_markdown EUR lasts"
else
  echo "FAIL /opportunities_markdown → leftover dollar scan lasts"
  fail=1
fi
rm -f "$_opp_md"
_desk_html="$(mktemp)"
_desk_code="$(curl -sS -o "$_desk_html" -w "%{http_code}" --max-time 20 "${BASE}/desk" || echo "000")"
if [[ "$_desk_code" == "200" ]] && ! grep -qE '€[0-9.]+e\+[0-9]+' "$_desk_html"; then
  echo "OK   /desk euro lasts (no scientific)"
else
  echo "FAIL /desk → scientific euro scan last"
  fail=1
fi
rm -f "$_desk_html"
check "/desk/ops" "cycle "
check "/desk/ops" "this pass"
check "/desk/ops" "Last full cycle"
check "/desk/ops" "Ledger last fill"
check "/desk/breadth" "Scan pulse"
check "/desk/book" "Holdings"
check "/desk/ideas" "Paper candidates"
check "/desk/ideas" "live scan"
check "/desk/ideas" "cycle "
check "/desk/ideas" "this pass"
check "/desk/ideas" "Listed funds"
check "/desk/ideas" "Crypto leaders"
check "/desk/ideas" "Stock breakouts"
check "/desk/ideas" "Watched repos"
check "/desk/ideas" "Book learning"
check "/desk/ideas" "ideas-live-rr"
check "/desk/ops" "ops-ai-mode"
check "/desk/ops" "Book learning"
check "/desk/ops" "ops-live-rr"
check "/desk/api" "scan_breadth"
check "/desk/api/leaderboard" "price_coverage"
check "/desk/api/leaderboard" "live_rr"
check "/desk/api/charts" "from_buy"
check "/desk/api/charts" "screener_counts"
check "/desk/api/charts" "live_rr"
check "/portfolio_markdown" "Learn:"
check "/portfolio_markdown" "Last exit:"
check "/opportunities_markdown" "Learn:"
check "/opportunities_markdown" "Last exit:"
check "/portfolio_markdown" "Live RR:"
check "/opportunities_markdown" "Live RR:"
check "/health" "live_rr"
check "/desk/api" "live_rr"
check "/portfolio_table" "Learn ·"
check "/portfolio_table" "Last exit ·"
check "/trades_table" "Learn ·"
check "/trades_table" "Last exit ·"
check "/trades_table" "Live RR ·"
check "/health" "learn_ready"
check "/health" "last_exit_ready"
check "/desk/static/charts.js" "renderScreenerCountsGlance"
check "/desk/static/charts.js" "listed funds"
check "/desk/api/config" "ai_mode"
# Mode A: named account without portfolio.json must not look like a €0 reset.
check "/desk?account=zzzmissing" "missing ledger"
check "/desk/static/desk.css" ""
check "/desk/static/charts.js" ""
check "/desk/static/d3.min.js" ""
check "/desk/static/desk.js" "ops-config"

# JSON field presence
api_json="$(mktemp)"
if curl -sf --max-time 20 "${BASE}/desk/api" -o "$api_json" \
  && python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); assert "scan_breadth" in d and "holdings" in d and "live_rr" in d and "live_rr_ready" in d' "$api_json"; then
  echo "OK   /desk/api fields"
else
  echo "FAIL /desk/api missing scan_breadth, holdings, or live_rr"
  fail=1
fi
rm -f "$api_json"

if [[ "$fail" -ne 0 ]]; then
  echo "SMOKE FAILED"
  exit 1
fi
echo "SMOKE PASSED"
