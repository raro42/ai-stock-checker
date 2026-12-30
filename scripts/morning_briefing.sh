#!/usr/bin/env bash
# Build a morning briefing of overnight work (local TZ). Writes docs/history/morning_YYYY-MM-DD.md
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
# Local calendar day + 18h lookback (ASC_LOCAL_TZ / OLLAMA_AUTOSEARCH_TZ / system)
read -r DAY TZ_NAME SINCE < <(python3 -c "from datetime import datetime,timedelta; from zoneinfo import ZoneInfo; from stock_checker.autoresearch_schedule import night_window_bounds as b; tz=b()[2]; n=datetime.now(ZoneInfo(tz)); print(n.strftime('%Y-%m-%d'), tz, (n-timedelta(hours=18)).strftime('%Y-%m-%d %H:%M'))")
OUT="$ROOT/docs/history/morning_${DAY}.md"
mkdir -p "$ROOT/docs/history"

{
  echo "# Morning briefing — ${DAY} (${TZ_NAME})"
  echo
  echo "Night workshift enhancements for review."
  echo
  echo "## Git commits (last ~18h)"
  echo
  echo '```'
  git log --since="$SINCE" --pretty=format:'%h %ad %s' --date=format:'%Y-%m-%d %H:%M' || true
  echo
  echo '```'
  echo
  echo "## Autoresearch keeps / discards"
  echo
  if [[ -f autoresearch/results.tsv ]]; then
    echo '```'
    tail -n 15 autoresearch/results.tsv
    echo '```'
  else
    echo "_No results.tsv yet._"
  fi
  echo
  echo "## Benchmark (if present)"
  echo
  if [[ -f autoresearch/benchmark_latest.txt ]]; then
    echo '```'
    cat autoresearch/benchmark_latest.txt
    echo '```'
  else
    echo "_No benchmark_latest.txt._"
  fi
  echo
  echo "## Watchdog"
  echo
  if [[ -f data/watchdog/status.txt ]]; then
    echo '```'
    cat data/watchdog/status.txt
    echo '```'
  else
    echo "_No watchdog status._"
  fi
  echo
  # FinRobot / portfolio AI / xang1234: calm HTTP alone cannot hide /health
  # ledger·LLM·Debate·realized·thin shards·live RR thin that healthcheck/watchdog/smoke
  # already speak via openbb_health_honesty (peer; morning review surface).
  echo "## OpenBB /health honesty"
  echo
  echo '```'
  _obb_base="${OPENBB_BACKEND_URL:-http://127.0.0.1:7779}"
  _health_body="$(mktemp)"
  _health_code="$(curl -sS -o "$_health_body" -w "%{http_code}" --max-time 5 "${_obb_base}/health" 2>/dev/null || echo "000")"
  if [[ "$_health_code" == "200" ]]; then
    _honesty="$(python3 -m stock_checker.openbb_health_honesty <"$_health_body" 2>/dev/null || true)"
    if [[ -n "${_honesty}" ]]; then
      echo "HTTP ${_health_code}"
      printf '%s\n' "${_honesty}"
    else
      echo "OK openbb HTTP ${_health_code} · quiet"
    fi
  else
    echo "openbb /health unreachable · HTTP ${_health_code:-000}"
  fi
  rm -f "$_health_body"
  echo '```'
  echo
  echo "## Paper book"
  echo
  if [[ -f data/portfolio.json ]]; then
    echo '```json'
    cat data/portfolio.json
    echo '```'
  fi
  echo
  echo "## External GitHub idea watch"
  echo
  if [[ -f data/github_watch/latest.md ]]; then
    # Keep briefing short — highlights only
    python3 - <<'PY'
from pathlib import Path
p = Path("data/github_watch/latest.json")
if not p.exists():
    print("_No github watch digest._")
else:
    import json
    d = json.loads(p.read_text())
    print(f"_Generated {d.get('generated_at')} — {d.get('update_count', 0)} repos with new activity._")
    print()
    for b in (d.get("idea_bullets") or [])[:12]:
        print(f"- {b}")
    if not d.get("idea_bullets"):
        print("- Quiet since last check (see docs/history/github_watch_latest.md)")
PY
  else
    echo "_Run \`./scripts/run_github_watch_once.sh\` to seed the watchlist digest._"
  fi
  echo
  echo "## Suggested focus today"
  echo
  echo "- Read IMPROVEMENT.md Next items"
  echo "- Only promote strategies that beat buy-and-hold"
  echo "- Check intelligent-trader logs if watchdog flagged issues"
  echo
} >"$OUT"

echo "Wrote $OUT"
cat "$OUT"
