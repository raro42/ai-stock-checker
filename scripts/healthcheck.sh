#!/usr/bin/env bash
# Full stack health for friends / overnight (trader, OpenBB, Ollama, portfolio).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
fail=0

ok() { echo "OK  $*"; }
bad() { echo "FAIL $*"; fail=1; }

echo "=== AI Stock Checker health $(date -u +%Y-%m-%dT%H:%MZ) ==="

if docker compose ps --status running -q intelligent-trader 2>/dev/null | grep -q .; then
  ok "intelligent-trader running"
  pin_line="$(
    docker compose exec -T intelligent-trader python3 -c \
      'from stock_checker.runtime_pin import format_health_line; print(format_health_line())' \
      2>/dev/null || true
  )"
  if [[ "$pin_line" == OK* ]]; then
    ok "${pin_line#OK  }"
  elif [[ "$pin_line" == FAIL* ]]; then
    bad "${pin_line#FAIL  }"
  else
    echo "WARN runtime pin check skipped (trader exec failed — rebuild image?)"
  fi
else
  bad "intelligent-trader not running — docker compose up -d intelligent-trader"
fi

if docker compose ps --status running -q openbb-backend 2>/dev/null | grep -q .; then
  ok "openbb-backend running"
else
  bad "openbb-backend not running — docker compose up -d openbb-backend"
fi

# FinRobot / portfolio AI / xang1234: HTTP 200 alone cannot hide /health
# honesty (ledger damage, thin trades/holdings, last-known LLM, Debate
# unavailable, thin realized, Book live RR thin).
_health_json="$(curl -sf --max-time 3 http://127.0.0.1:7779/health 2>/dev/null || true)"
if [[ -n "${_health_json}" ]]; then
  ok "openbb HTTP :7779/health"
  while IFS= read -r _hline; do
    [[ -z "${_hline}" ]] && continue
    case "${_hline}" in
      FAIL\ *) bad "${_hline#FAIL }" ;;
      WARN\ *) echo "WARN ${_hline#WARN }" ;;
    esac
  done < <(
    printf '%s' "${_health_json}" | python3 -m stock_checker.openbb_health_honesty 2>/dev/null || true
  )
else
  bad "openbb HTTP :7779 — ./scripts/openbb_connection_check.sh"
fi
unset _health_json _hline

ai_mode="$(
  if [[ -n "${AI_MODE:-}" ]]; then
    printf '%s' "$AI_MODE"
  elif [[ -f .env ]]; then
    grep -E '^AI_MODE=' .env | tail -1 | cut -d= -f2- | tr -d "\"'"
  fi
)"
# Probe loopback + docker0 tunnel bind (amvara8) — not 127.0.0.1 alone.
# FinRobot classify: keep stderr ``unreachable · connect|timeout|…`` (do not
# discard) so bare "not reachable" cannot hide tunnel vs timeout.
_ollama_err="$(mktemp)"
ollama_base="$(python3 -m stock_checker.ollama_endpoint 2>"$_ollama_err" || true)"
ollama_bit="$(head -n1 "$_ollama_err" 2>/dev/null | tr -d '\r' || true)"
rm -f "$_ollama_err"
ollama_bit="${ollama_bit:-unreachable · unknown}"
if [[ -n "${ollama_base}" ]]; then
  ok "ollama ${ollama_base}"
elif [[ "${ai_mode}" == "off" ]]; then
  echo "WARN ollama ${ollama_bit} (AI_MODE=off — optional)"
else
  bad "ollama ${ollama_bit} — ollama serve / amvara8 tunnel"
fi

laya_advisory="$(
  if [[ -n "${LAYA_ADVISORY:-}" ]]; then
    printf '%s' "$LAYA_ADVISORY"
  elif [[ -f .env ]]; then
    grep -E '^LAYA_ADVISORY=' .env | tail -1 | cut -d= -f2- | tr -d "\"'"
  fi
)"
laya_url="$(
  if [[ -n "${LAYA_BASE_URL:-}" ]]; then
    printf '%s' "$LAYA_BASE_URL"
  elif [[ -f .env ]]; then
    grep -E '^LAYA_BASE_URL=' .env | tail -1 | cut -d= -f2- | tr -d "\"'"
  fi
)"
# Same first-reachable bind as the advisory client (loopback → docker0).
# A leftover 127.0.0.1 URL used to make healthcheck curl miss while the
# client already fell back; watchdog never probed LAYA at all.
export LAYA_ADVISORY="${laya_advisory}"
export LAYA_BASE_URL="${laya_url}"
if [[ -z "${JEV_BASE_URL:-}" && -f .env ]]; then
  _jev="$(grep -E '^JEV_BASE_URL=' .env | tail -1 | cut -d= -f2- | tr -d "\"'" || true)"
  [[ -n "${_jev}" ]] && export JEV_BASE_URL="${_jev}"
  unset _jev
fi
case "${laya_advisory}" in
  1|true|TRUE|yes|YES|on|ON)
    _laya_err="$(mktemp)"
    laya_base="$(python3 -m stock_checker.laya_decision 2>"$_laya_err" || true)"
    rm -f "$_laya_err"
    if [[ -n "${laya_base}" ]]; then
      ok "laya ${laya_base} (advisory on · not a gate)"
    else
      echo "WARN laya unreachable (advisory fail-open · not a gate) url=${laya_url:-unset}"
    fi
    ;;
  *)
    echo "OK  laya advisory off (compose default)"
    ;;
esac

if pgrep -f 'run_ollama_autoresearch_loop.sh' >/dev/null 2>&1; then
  if [[ "$(python3 -m stock_checker.autoresearch_schedule in_window 2>/dev/null || echo 0)" == "1" ]]; then
    ok "ollama autoresearch loop (night window active)"
  else
    ok "ollama autoresearch loop (day idle; night window = local TZ 23:00-05:00)"
  fi
else
  if [[ "${ai_mode}" == "off" ]]; then
    echo "WARN ollama autoresearch loop not running (AI_MODE=off)"
  elif [[ "${REQUIRE_OVERNIGHT_LOOPS:-0}" == "1" ]]; then
    bad "ollama autoresearch loop not running"
  else
    echo "WARN ollama autoresearch loop not running (optional overnight)"
  fi
fi

if pgrep -f 'run_watchdog_loop.sh' >/dev/null 2>&1; then
  ok "watchdog loop"
else
  if [[ "${REQUIRE_OVERNIGHT_LOOPS:-0}" == "1" ]]; then
    bad "watchdog loop not running"
  else
    echo "WARN watchdog loop not running (optional overnight)"
  fi
fi

if pgrep -f 'run_improve_loop.sh' >/dev/null 2>&1; then
  ok "improve loop"
else
  if [[ "${REQUIRE_OVERNIGHT_LOOPS:-0}" == "1" ]]; then
    bad "improve loop not running"
  else
    echo "WARN improve loop not running (optional overnight)"
  fi
fi

LABEL="com.raro42.ai-stock-checker.overnight-loops"
UID_NUM="$(id -u)"
UNIT="ai-stock-checker-overnight-loops.timer"
keepalive_ok=0
if command -v launchctl >/dev/null 2>&1 && launchctl print "gui/${UID_NUM}/${LABEL}" >/dev/null 2>&1; then
  ok "LaunchAgent $LABEL loaded"
  keepalive_ok=1
fi
if command -v systemctl >/dev/null 2>&1 && systemctl is-enabled --quiet "$UNIT" 2>/dev/null && systemctl is-active --quiet "$UNIT" 2>/dev/null; then
  ok "systemd timer $UNIT"
  keepalive_ok=1
fi
if [[ "$keepalive_ok" -eq 0 ]]; then
  if [[ "${REQUIRE_OVERNIGHT_LOOPS:-0}" == "1" ]]; then
    bad "overnight keep-alive missing — ./scripts/install_overnight_keepalive.sh"
  else
    echo "WARN overnight keep-alive not loaded — ./scripts/install_overnight_keepalive.sh"
  fi
fi

if pgrep -f 'run_github_watch_loop.sh' >/dev/null 2>&1; then
  ok "github idea watch loop"
else
  echo "WARN github idea watch loop not running (optional — ./scripts/run_github_watch_loop.sh)"
fi

if [[ -f data/github_watch/latest.json ]]; then
  python3 - <<'PY'
import json
from pathlib import Path
d = json.loads(Path("data/github_watch/latest.json").read_text())
print(f"OK  github_watch repos={d.get('repo_count')} updates={d.get('update_count')} at={d.get('generated_at')}")
PY
fi

if [[ -f data/portfolio.json ]]; then
  python3 - <<'PY'
import json
from pathlib import Path
p = json.loads(Path("data/portfolio.json").read_text())
h = p.get("holdings") or {}
cash = float(p.get("cash") or 0)
fees = float(p.get("total_fees_paid") or 0)
print(f"OK  portfolio cash=€{cash:,.2f} holdings={list(h)} fees=€{fees:,.2f}")
note = p.get("reset_note")
if note:
    print(f"     note: {note}")
PY
else
  bad "data/portfolio.json missing"
fi

if [[ -f data/watchdog/status.txt ]]; then
  echo "--- watchdog status ---"
  cat data/watchdog/status.txt
fi

echo "--- intelligent-trader (last 12 lines) ---"
# The docker logs tail flag can hang on the json-file driver after Ollama/LAYA
# already probed OK (GitHub #7). Watchdog already reads `--since`.
docker logs --since 30m intelligent-trader 2>&1 | tail -n 12 || true

if [[ "$fail" -ne 0 ]]; then
  echo "=== HEALTH FAIL ==="
  exit 1
fi
echo "=== HEALTH OK ==="
exit 0
