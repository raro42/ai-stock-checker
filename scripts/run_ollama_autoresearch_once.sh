#!/usr/bin/env bash
# One Ollama-proposed autoresearch experiment (host Python → Ollama; Docker for backtest).
# Refuses daytime runs unless OLLAMA_AUTOSEARCH_FORCE=1 (night window: 23:00–05:00 local TZ).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
# Prefer a reachable host (loopback or docker0). A preset 127.0.0.1 from
# sprint used to skip resolve and call the closed house loopback port.
_resolved="$(python3 -m stock_checker.ollama_endpoint 2>/dev/null || true)"
if [[ -n "${_resolved}" ]]; then
  export OLLAMA_HOST="${_resolved}"
elif [[ -z "${OLLAMA_HOST:-}" ]]; then
  export OLLAMA_HOST="http://127.0.0.1:11434"
fi
export OLLAMA_AUTOSEARCH_MODEL="${OLLAMA_AUTOSEARCH_MODEL:-gemma4:latest}"
# Push keeps automatically when set (optional)
export OLLAMA_AUTOSEARCH_PUSH="${OLLAMA_AUTOSEARCH_PUSH:-0}"

if [[ "$(python3 -m stock_checker.autoresearch_schedule in_window)" != "1" ]]; then
  echo "skip: outside autoresearch night window ($(python3 -m stock_checker.autoresearch_schedule status))"
  echo "hint: wait for local 23:00 (see status tz=…), or set OLLAMA_AUTOSEARCH_FORCE=1 for a manual daytime run"
  exit 0
fi

python3 "$ROOT/scripts/ollama_autoresearch_worker.py" "$@"
