#!/usr/bin/env bash
# Verify OpenBB custom backend is reachable for Connections UI.
# FinRobot / portfolio AI / xang1234: HTTP 200 on /health alone cannot hide
# ledger damage, thin trades/holdings, last-known LLM, Debate unavailable,
# thin realized, or Book live RR thin that healthcheck/watchdog already speak via openbb_health_honesty.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
BASE="${OPENBB_BACKEND_URL:-http://127.0.0.1:7779}"
fail=0
echo "Checking $BASE ..."
for path in /health /widgets.json /apps.json / /desk; do
  code="$(curl -sS -o /tmp/obb_chk.out -w '%{http_code}' --max-time 5 "$BASE$path" || echo 000)"
  # Root ``/`` redirects to ``/desk`` (302) — that is ready, not broken.
  if [[ "$code" == "200" || ( "$path" == "/" && "$code" == "302" ) ]]; then
    echo "OK  $code $path"
    if [[ "$path" == "/health" ]]; then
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
        python3 -m stock_checker.openbb_health_honesty </tmp/obb_chk.out 2>/dev/null || true
      )
    fi
  else
    echo "FAIL $code $path"
    fail=1
  fi
done
if [[ "$fail" -ne 0 ]]; then
  echo "Start with: docker compose up -d openbb-backend"
  echo "If OpenBB Test hangs: allow local network for https://pro.openbb.co in the browser."
  echo "FAIL on /health honesty = damaged/missing ledger (or other honesty FAIL) — HTTP alone is not enough."
  exit 1
fi
echo "Backend ready. In OpenBB Connections use URL: $BASE"
echo "If Test hangs after this check passes → browser local-network permission (not our API)."
exit 0
