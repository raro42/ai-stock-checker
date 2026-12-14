#!/usr/bin/env bash
# Ensure overnight loops are running (idempotent). Safe to cron / systemd / LaunchAgent every 15m.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
mkdir -p data
# Default on when launched from keep-alive; export ASC_CURSOR_IMPROVE=0 to tick-only.
export ASC_CURSOR_IMPROVE="${ASC_CURSOR_IMPROVE:-1}"
export OLLAMA_AUTOSEARCH_PUSH="${OLLAMA_AUTOSEARCH_PUSH:-1}"
export OLLAMA_AUTOSEARCH_TZ="${OLLAMA_AUTOSEARCH_TZ:-Europe/Berlin}"
export OLLAMA_AUTOSEARCH_NIGHT_START="${OLLAMA_AUTOSEARCH_NIGHT_START:-23}"
export OLLAMA_AUTOSEARCH_NIGHT_END="${OLLAMA_AUTOSEARCH_NIGHT_END:-5}"
TS="$(date -u +%Y-%m-%dT%H:%MZ)"
echo "$TS ensure_overnight_loops ASC_CURSOR_IMPROVE=$ASC_CURSOR_IMPROVE NIGHT_END=$OLLAMA_AUTOSEARCH_NIGHT_END TZ=$OLLAMA_AUTOSEARCH_TZ"

if command -v docker >/dev/null 2>&1; then
  docker compose up -d intelligent-trader openbb-backend >/dev/null 2>&1 || echo "WARN: docker compose up failed"
fi

# FinRobot / portfolio AI / xang1234: calm compose-up + loop pids alone cannot hide
# /health ledger·LLM·Debate·realized·thin shards that healthcheck/watchdog/smoke/
# morning already speak via openbb_health_honesty (keep-alive peer; speak-only).
_obb_base="${OPENBB_BACKEND_URL:-http://127.0.0.1:7779}"
_health_body="$(mktemp)"
_health_code="$(curl -sS -o "$_health_body" -w "%{http_code}" --max-time 5 "${_obb_base}/health" 2>/dev/null || echo "000")"
if [[ "$_health_code" == "200" ]]; then
  _honesty="$(python3 -m stock_checker.openbb_health_honesty <"$_health_body" 2>/dev/null || true)"
  if [[ -n "${_honesty}" ]]; then
    echo "openbb /health HTTP ${_health_code}"
    printf '%s\n' "${_honesty}"
  else
    echo "ok: openbb /health quiet"
  fi
else
  echo "WARN: openbb /health unreachable · HTTP ${_health_code:-000}"
fi
rm -f "$_health_body"

# Resolve usable host Ollama (loopback or docker0 tunnel) — not 127.0.0.1 alone.
# FinRobot classify: keep stderr ``unreachable · connect|…`` for skip honesty.
_ollama_err="$(mktemp)"
ollama_base="$(python3 -m stock_checker.ollama_endpoint 2>"$_ollama_err" || true)"
ollama_bit="$(head -n1 "$_ollama_err" 2>/dev/null | tr -d '\r' || true)"
rm -f "$_ollama_err"
if [[ -n "${ollama_base}" ]]; then
  export OLLAMA_HOST="${ollama_base}"
fi
ollama_up() {
  [[ -n "${ollama_base}" ]]
}

for s in run_watchdog_loop run_github_watch_loop run_improve_loop run_ollama_autoresearch_loop run_morning_briefing_loop; do
  if pgrep -f "scripts/${s}.sh" >/dev/null 2>&1; then
    echo "ok: $s"
    continue
  fi
  if [ "$s" = "run_ollama_autoresearch_loop" ] && ! ollama_up; then
    echo "skip: $s (${ollama_bit:-unreachable · unknown})"
    continue
  fi
  if [ "$s" = "run_ollama_autoresearch_loop" ]; then
    nohup env \
      OLLAMA_HOST="${OLLAMA_HOST}" \
      OLLAMA_AUTOSEARCH_PUSH=1 \
      OLLAMA_AUTOSEARCH_TZ="$OLLAMA_AUTOSEARCH_TZ" \
      OLLAMA_AUTOSEARCH_NIGHT_START="$OLLAMA_AUTOSEARCH_NIGHT_START" \
      OLLAMA_AUTOSEARCH_NIGHT_END="$OLLAMA_AUTOSEARCH_NIGHT_END" \
      bash "$ROOT/scripts/${s}.sh" >>"data/${s}.log" 2>&1 &
  elif [ "$s" = "run_improve_loop" ]; then
    nohup env ASC_CURSOR_IMPROVE="$ASC_CURSOR_IMPROVE" bash "$ROOT/scripts/${s}.sh" >>"data/${s}.log" 2>&1 &
  else
    nohup bash "$ROOT/scripts/${s}.sh" >>"data/${s}.log" 2>&1 &
  fi
  echo "started: $s pid=$!"
done
