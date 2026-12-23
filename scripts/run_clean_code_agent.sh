#!/usr/bin/env bash
# Clean-code agent: review + optional --apply safe fixes (gemma4 advisory on host).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
_resolved="$(python3 -m stock_checker.ollama_endpoint 2>/dev/null || true)"
if [[ -n "${_resolved}" ]]; then
  export OLLAMA_HOST="${_resolved}"
elif [[ -z "${OLLAMA_HOST:-}" ]]; then
  export OLLAMA_HOST="http://127.0.0.1:11434"
fi
export AI_MODEL="${AI_MODEL:-gemma4:latest}"
export OLLAMA_CLEAN_MODEL="${OLLAMA_CLEAN_MODEL:-gemma4:latest}"
python3 "$ROOT/scripts/clean_code_agent.py" "$@"
