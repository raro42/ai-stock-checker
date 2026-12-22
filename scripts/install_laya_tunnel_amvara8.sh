#!/usr/bin/env bash
# Install a durable SSH tunnel: amvara8 ollaya → local docker0 :11435
# (e.g. 172.17.0.1:11435) so containers reach host.docker.internal.
# For any Linux Docker desk that can SSH to amvara8 (amvara3 live desk, or amvara2).
# Public ollaya stays loopback on amvara8. Do not bind 0.0.0.0 on the desk host.
# Requires: ssh Host "amvara8" that can curl 127.0.0.1:11435 there.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
UNIT_NAME="ai-stock-checker-laya-amvara8.service"
UNIT_PATH="/etc/systemd/system/${UNIT_NAME}"
REMOTE_HOST="${LAYA_TUNNEL_HOST:-amvara8}"
REMOTE_PORT="${LAYA_TUNNEL_REMOTE_PORT:-11435}"

# Containers reach the host via host-gateway (usually docker0), not 127.0.0.1.
# Binding only the docker bridge keeps LAYA off the public NIC.
if [[ -n "${LAYA_TUNNEL_BIND:-}" ]]; then
  LOCAL_BIND="${LAYA_TUNNEL_BIND}"
else
  DOCKER_GW="$(ip -4 -o addr show docker0 2>/dev/null | awk '{print $4}' | cut -d/ -f1 | head -1 || true)"
  if [[ -z "${DOCKER_GW}" ]]; then
    echo "Could not find docker0 IPv4. Set LAYA_TUNNEL_BIND=172.17.0.1:11435 (or your host-gateway)."
    exit 1
  fi
  LOCAL_BIND="${DOCKER_GW}:11435"
fi

if [[ "$(uname -s)" != "Linux" ]]; then
  echo "This tunnel installer is for a Linux Docker desk host (amvara3 or amvara2)."
  exit 1
fi
if [[ "$(id -u)" -ne 0 ]]; then
  echo "Run as root (needs systemd + ssh to ${REMOTE_HOST})."
  exit 1
fi

SSH_BIN="$(command -v ssh)"
systemctl stop "${UNIT_NAME}" 2>/dev/null || true

cat >"${UNIT_PATH}" <<EOF
[Unit]
Description=AI Stock Checker — tunnel LAYA/ollaya from ${REMOTE_HOST} to ${LOCAL_BIND}
After=network-online.target docker.service
Wants=network-online.target

[Service]
Type=simple
ExecStart=${SSH_BIN} -N \\
  -o ExitOnForwardFailure=yes \\
  -o ServerAliveInterval=30 \\
  -o ServerAliveCountMax=3 \\
  -o BatchMode=yes \\
  -L ${LOCAL_BIND}:127.0.0.1:${REMOTE_PORT} \\
  ${REMOTE_HOST}
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable --now "${UNIT_NAME}"
sleep 1
systemctl --no-pager --full status "${UNIT_NAME}" || true

SMOKE_URL="http://${LOCAL_BIND}/"
echo
echo "Smoke host: curl -sS -m 8 ${SMOKE_URL}"
curl -sS -m 8 "${SMOKE_URL}" | head -c 240 || {
  echo
  echo "Tunnel unit is up but ollaya did not answer yet. Check: journalctl -u ${UNIT_NAME} -n 50"
  exit 1
}
echo
echo
echo "Bind is ${LOCAL_BIND} (docker bridge only — not 0.0.0.0)."
echo "House .env (never commit):"
echo "  LAYA_BASE_URL=http://host.docker.internal:11435"
echo "  LAYA_MODEL=laya:en"
echo "  LAYA_ADVISORY=1"
echo "Do not point at harm-intent or catalog fine-tunes."
echo "Advisory stays fail-open and is not a buy gate."
echo "Repo note: ${ROOT}/docs/history/laya_amvara8_tunnel_2026-12-21.md"
