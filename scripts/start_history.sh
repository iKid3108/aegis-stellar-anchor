#!/usr/bin/env bash
# start_history.sh — catat setiap start bot ke history log append-only.
# Sumber identitas: SUDO_USER (jika via sudo), lalu USER/LOGNAME, lalu uid.
# Log: /var/lib/aegis/start_history.log (root-only dir), fallback ./start_history.log.
set -euo pipefail

ACTOR="${SUDO_USER:-${AEGIS_ACTOR:-${USER:-$(id -un)}}}"
WHEN="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
PID="$$"
TTY_NAME="$(ps -o tty= -p $PPID 2>/dev/null | tr -d ' ' || true)"
CMDLINE="$(tr '\0' ' ' < /proc/$PPID/cmdline 2>/dev/null || true)"
PPID_USER="$(ps -o user= -p $PPID 2>/dev/null || true)"
LOG_DIR="/var/lib/aegis"
LOG_FILE="$LOG_DIR/start_history.log"
if [ ! -w "$LOG_DIR" ] 2>/dev/null || ! mkdir -p "$LOG_DIR" 2>/dev/null; then
  LOG_FILE="./start_history.log"
fi
ENTRY="$WHEN actor=$ACTOR pid=$PID ppid=$PPID ppid_user=$PPID_USER tty=${TTY_NAME:-none} cmdline=${CMDLINE:-unknown}"
printf '%s\n' "$ENTRY" >> "$LOG_FILE"
echo "$ENTRY" >&2
