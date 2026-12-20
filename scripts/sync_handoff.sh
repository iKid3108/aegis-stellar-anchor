#!/usr/bin/env bash
set -euo pipefail
COORD="${AEGIS_COORD_DIR:-/var/lib/aegis-quartet/coordination}"
REPO="${AEGIS_REPO_DIR:-/var/lib/aegis-quartet/kimi-workspace/aegis-stellar-anchor}"
mkdir -p "$REPO/handoff"
if [ -f "$COORD/queue.json" ]; then
  cp "$COORD/queue.json" "$REPO/handoff/queue.json"
fi
if [ -f "$COORD/status.md" ]; then
  cp "$COORD/status.md" "$REPO/handoff/STATUS.md"
fi
echo "handoff disinkronkan ke $REPO/handoff"
ls -la "$REPO/handoff"
