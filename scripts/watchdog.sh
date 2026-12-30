#!/usr/bin/env bash
# Overnight watchdog: health checks, auto-restarts, escalate code bugs to agent.
# Exit 0 = healthy (or auto-fixed). Exit 2 = needs agent (emits tick line on stdout when --tick).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
mkdir -p "$ROOT/data/watchdog" "$ROOT/autoresearch"
LOG="$ROOT/data/watchdog/watchdog.log"
STATUS="$ROOT/data/watchdog/status.txt"
PIDDIR="$ROOT/data/watchdog"
EMIT_TICK=0
[[ "${1:-}" == "--tick" ]] && EMIT_TICK=1

ts() { date -u +%Y-%m-%dT%H:%MZ; }
log() { echo "$(ts) $*" | tee -a "$LOG"; }

needs_agent=0
agent_reasons=()

mark_agent() {
  needs_agent=1
  agent_reasons+=("$1")
  log "NEEDS_AGENT: $1"
}

ensure_compose() {
  local svc="$1"
  if ! docker compose ps --status running -q "$svc" 2>/dev/null | grep -q .; then
    log "RESTART: $svc not running"
    docker compose up -d --build "$svc" >>"$LOG" 2>&1 || true
    sleep 2
    if ! docker compose ps --status running -q "$svc" 2>/dev/null | grep -q .; then
      mark_agent "compose service $svc failed to start"
    else
      log "OK: restarted $svc"
    fi
  else
    log "OK: $svc running"
  fi
}

check_trader_tracebacks() {
  local lines count
  lines="$(docker logs --since 30m intelligent-trader 2>&1 | tail -n 400 || true)"
  count="$(echo "$lines" | grep -cE 'Traceback \(most recent call last\)' || true)"
  if [[ "${count:-0}" -lt 1 ]]; then
    return 0
  fi
  # Overnight DNS blips print chained Tracebacks (curl_cffi → yfinance → ValueError).
  # Those are not code bugs — warn only; escalate when Tracebacks lack network markers.
  if echo "$lines" | grep -qE 'Could not resolve host|NameResolutionError|Temporary failure in name resolution|Failed to resolve|curl: \(6\)'; then
    log "WARN: trader DNS/network traceback storm (count=$count, ignored as transient)"
    return 0
  fi
  if [[ "${count:-0}" -ge 2 ]]; then
    mark_agent "intelligent-trader repeated Traceback in last 30m (count=$count)"
  else
    log "WARN: trader traceback seen once (watching)"
  fi
}

ai_mode() {
  if [[ -n "${AI_MODE:-}" ]]; then
    printf '%s' "$AI_MODE"
    return
  fi
  if [[ -f "$ROOT/.env" ]]; then
    grep -E '^AI_MODE=' "$ROOT/.env" | tail -1 | cut -d= -f2- | tr -d "\"'"
  fi
}

check_ollama() {
  # Loopback-only lied when the amvara8 tunnel binds docker0 (172.17.0.1).
  # FinRobot classify: keep stderr bit so bare "not reachable" cannot hide why.
  local _err ollama_bit
  _err="$(mktemp)"
  ollama_base="$(python3 -m stock_checker.ollama_endpoint 2>"$_err" || true)"
  ollama_bit="$(head -n1 "$_err" 2>/dev/null | tr -d '\r' || true)"
  rm -f "$_err"
  ollama_bit="${ollama_bit:-unreachable · unknown}"
  if [[ -n "${ollama_base}" ]]; then
    log "OK: ollama reachable (${ollama_base})"
    export OLLAMA_HOST="${ollama_base}"
    return
  fi
  if [[ "$(ai_mode)" == "off" ]]; then
    log "WARN: ollama ${ollama_bit} (AI_MODE=off — skip)"
    return
  fi
  mark_agent "ollama ${ollama_bit} — ollama serve / amvara8 tunnel"
}

_env_or_dotenv() {
  local key="$1"
  if [[ -n "${!key:-}" ]]; then
    printf '%s' "${!key}"
    return
  fi
  if [[ -f "$ROOT/.env" ]]; then
    grep -E "^${key}=" "$ROOT/.env" | tail -1 | cut -d= -f2- | tr -d "\"'"
  fi
}

ensure_tunnel_unit() {
  # House tunnels Restart=always, but a stopped enabled unit stays down
  # until someone starts it. Keep-alive/watchdog run as root on amvara3.
  local unit="$1"
  command -v systemctl >/dev/null 2>&1 || return 0
  systemctl is-enabled --quiet "$unit" 2>/dev/null || return 0
  if systemctl is-active --quiet "$unit" 2>/dev/null; then
    return 0
  fi
  log "RESTART: $unit inactive"
  systemctl start "$unit" >/dev/null 2>&1 || true
}

check_laya() {
  # Advisory is fail-open and not a buy gate — WARN, do not mark_agent.
  # Watchdog used to stay quiet while healthcheck already WARNed a dead
  # docker0 :11435 bind (GitHub #7).
  local advisory url base
  advisory="$(_env_or_dotenv LAYA_ADVISORY)"
  url="$(_env_or_dotenv LAYA_BASE_URL)"
  export LAYA_ADVISORY="${advisory}"
  export LAYA_BASE_URL="${url}"
  if [[ -z "${JEV_BASE_URL:-}" ]]; then
    export JEV_BASE_URL="$(_env_or_dotenv JEV_BASE_URL)"
  fi
  case "${advisory}" in
    1|true|TRUE|yes|YES|on|ON) ;;
    *)
      log "OK: laya advisory off"
      return
      ;;
  esac
  ensure_tunnel_unit ai-stock-checker-laya-amvara8.service
  base="$(python3 -m stock_checker.laya_decision 2>/dev/null || true)"
  if [[ -n "${base}" ]]; then
    log "OK: laya reachable (${base})"
    return
  fi
  log "WARN: laya unreachable (advisory fail-open · not a gate) url=${url:-unset}"
}

check_openbb_http() {
  # FinRobot / portfolio AI / xang1234: HTTP 200 alone cannot hide /health
  # honesty (ledger damage, thin trades/holdings, last-known LLM, Debate
  # unavailable, thin realized, Book live RR thin). Restart only when
  # liveness fails — honesty WARN/FAIL stays speak-only (damaged ledger is
  # not fixed by bouncing).
  local _health_json _hline
  _health_json="$(curl -sf --max-time 3 "http://127.0.0.1:7779/health" 2>/dev/null || true)"
  if [[ -n "${_health_json}" ]]; then
    log "OK: openbb-backend HTTP"
    while IFS= read -r _hline; do
      [[ -z "${_hline}" ]] && continue
      case "${_hline}" in
        FAIL\ *)
          log "FAIL: ${_hline#FAIL }"
          mark_agent "${_hline#FAIL }"
          ;;
        WARN\ *)
          log "WARN: ${_hline#WARN }"
          ;;
      esac
    done < <(
      printf '%s' "${_health_json}" | python3 -m stock_checker.openbb_health_honesty 2>/dev/null || true
    )
    return
  fi
  if curl -sf --max-time 3 "http://127.0.0.1:7779/" >/dev/null \
    || curl -sf --max-time 3 "http://127.0.0.1:7779/widgets.json" >/dev/null; then
    log "OK: openbb-backend HTTP (no /health body)"
    return
  fi
  log "RESTART: openbb-backend HTTP failed"
  docker compose up -d --build openbb-backend >>"$LOG" 2>&1 || true
  sleep 2
  if ! curl -sf --max-time 3 "http://127.0.0.1:7779/widgets.json" >/dev/null; then
    mark_agent "openbb-backend HTTP still down after restart"
  fi
}

ensure_ollama_loop() {
  # Keep the supervisor process up 24/7; the loop itself sleeps outside
  # 23:00–05:00 Europe/Berlin and will not run experiments during the day.
  local _err ollama_bit
  _err="$(mktemp)"
  ollama_base="$(python3 -m stock_checker.ollama_endpoint 2>"$_err" || true)"
  ollama_bit="$(head -n1 "$_err" 2>/dev/null | tr -d '\r' || true)"
  rm -f "$_err"
  if [[ -z "${ollama_base}" ]]; then
    log "SKIP: ollama autoresearch loop (${ollama_bit:-unreachable · unknown})"
    return
  fi
  export OLLAMA_HOST="${ollama_base}"
  if pgrep -f 'run_ollama_autoresearch_loop.sh' >/dev/null 2>&1; then
    win="$(python3 -m stock_checker.autoresearch_schedule in_window 2>/dev/null || echo 0)"
    if [[ "$win" == "1" ]]; then
      log "OK: ollama autoresearch loop (in night window)"
    else
      log "OK: ollama autoresearch loop (day idle until night window)"
    fi
    return
  fi
  log "RESTART: ollama autoresearch loop (OLLAMA_HOST=${OLLAMA_HOST})"
  nohup env \
    OLLAMA_HOST="${OLLAMA_HOST}" \
    OLLAMA_AUTOSEARCH_PUSH=1 \
    OLLAMA_AUTOSEARCH_TZ="${OLLAMA_AUTOSEARCH_TZ:-Europe/Berlin}" \
    OLLAMA_AUTOSEARCH_NIGHT_START="${OLLAMA_AUTOSEARCH_NIGHT_START:-23}" \
    OLLAMA_AUTOSEARCH_NIGHT_END="${OLLAMA_AUTOSEARCH_NIGHT_END:-5}" \
    bash "$ROOT/scripts/run_ollama_autoresearch_loop.sh" \
    >>"$PIDDIR/ollama_loop.out" 2>&1 &
  echo $! >"$PIDDIR/ollama_loop.pid"
  sleep 1
  if pgrep -f 'run_ollama_autoresearch_loop.sh' >/dev/null 2>&1; then
    log "OK: ollama loop restarted pid=$(cat "$PIDDIR/ollama_loop.pid")"
  else
    mark_agent "failed to restart ollama autoresearch loop"
  fi
}

ensure_shell_loop() {
  # $1=pattern $2=name $3=command to start
  local pattern="$1" name="$2"
  shift 2
  if pgrep -f "$pattern" >/dev/null 2>&1; then
    log "OK: $name loop"
    return
  fi
  log "RESTART: $name loop"
  nohup bash -c "$*" >>"$PIDDIR/${name}.out" 2>&1 &
  echo $! >"$PIDDIR/${name}.pid"
  sleep 1
  if pgrep -f "$pattern" >/dev/null 2>&1; then
    log "OK: $name loop restarted"
  else
    mark_agent "failed to restart $name loop"
  fi
}

# --- run checks ---
log "=== watchdog start ==="
ensure_compose intelligent-trader
ensure_compose openbb-backend
check_openbb_http
check_trader_tracebacks
ensure_tunnel_unit ai-stock-checker-ollama-amvara8.service
check_ollama
check_laya
ensure_ollama_loop

ensure_shell_loop 'run_improve_loop.sh|AGENT_LOOP_TICK_improve' improve \
  "bash '$ROOT/scripts/run_improve_loop.sh'"

ensure_shell_loop 'AGENT_LOOP_TICK_docs' docs \
  'while true; do sleep 604800; echo '"'"'AGENT_LOOP_TICK_docs {"prompt":"WEEKLY DOCS UPDATE. Follow DOCS_MAINTENANCE.md. Fix stale docs. Commit+push. Short status."}'"'"'; done'

{
  echo "time=$(ts)"
  echo "needs_agent=$needs_agent"
  echo "reasons=${agent_reasons[*]:-none}"
} >"$STATUS"

if [[ "$needs_agent" -eq 1 ]]; then
  reason_joined="$(IFS='; '; echo "${agent_reasons[*]}")"
  log "=== watchdog NEEDS_AGENT ==="
  if [[ "$EMIT_TICK" -eq 1 ]]; then
    echo "AGENT_LOOP_TICK_watchdog {\"prompt\":\"WATCHDOG ALERT (CEST overnight). NEVER ask the human. Status: ${reason_joined}. Read data/watchdog/status.txt and data/watchdog/watchdog.log and recent docker logs for intelligent-trader/openbb-backend. Fix the bug or infra issue, verify with docker pytest offline and docker compose ps, commit+push per GIT.md, restart services/loops as needed. Update IMPROVEMENT.md if relevant. Short status only.\"}"
  fi
  exit 2
fi

log "=== watchdog healthy ==="
exit 0
