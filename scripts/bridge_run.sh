#!/usr/bin/env bash
set -euo pipefail

# Bridge runner for agent "aegis-bridge-glm".
# Credentials come from environment secrets only (TERA_ROUTER_API_KEY); no token is embedded here.

BASE_URL="${TERA_ROUTER_BASE_URL:-https://api.terarouter.xyz/v1}"
AGENT_NAME="${TERA_BRIDGE_AGENT:-aegis-bridge-glm}"
MODEL="${TERA_BRIDGE_MODEL:-glm-5.3-flash}"
MODE="run"
PROMPT=""

usage() {
  cat <<'USAGE'
Usage:
  scripts/bridge_run.sh --dry-run
  scripts/bridge_run.sh --prompt "message"

Environment:
  TERA_ROUTER_API_KEY   required, provided as a secret (agent: aegis-bridge-glm)
  TERA_ROUTER_BASE_URL  optional, default https://api.terarouter.xyz/v1
  TERA_BRIDGE_MODEL     optional, default glm-5.3-flash
USAGE
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run)
      MODE="dry-run"
      shift
      ;;
    --prompt)
      if [[ $# -lt 2 ]]; then
        echo "--prompt requires a value" >&2
        exit 2
      fi
      PROMPT="$2"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown argument: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

stamp() { date -u +%Y-%m-%dT%H:%M:%SZ; }

if [[ -z "${TERA_ROUTER_API_KEY:-}" ]]; then
  echo "[$(stamp)] FAIL agent=${AGENT_NAME} TERA_ROUTER_API_KEY is not set" >&2
  exit 1
fi

work_file="$(mktemp)"
trap 'rm -f "$work_file"' EXIT

if [[ "$MODE" == "dry-run" ]]; then
  status="$(curl -sS -o "$work_file" -w '%{http_code}' \
    -H "Authorization: Bearer ${TERA_ROUTER_API_KEY}" \
    "${BASE_URL}/models")"
  if [[ "$status" != "200" ]]; then
    echo "[$(stamp)] FAIL agent=${AGENT_NAME} model=${MODEL} GET /models http=${status}" >&2
    exit 1
  fi
  if ! python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); assert isinstance(d.get("data"), list)' "$work_file"; then
    echo "[$(stamp)] FAIL agent=${AGENT_NAME} GET /models response tidak valid" >&2
    exit 1
  fi
  echo "[$(stamp)] PASS agent=${AGENT_NAME} model=${MODEL} auth=ok GET /models http=${status}"
  exit 0
fi

if [[ -z "$PROMPT" ]]; then
  # Jalur produksi tanpa --prompt: pakai health-check prompt default agar mode run tetap tervalidasi end-to-end.
  PROMPT="Health check: reply with the single word OK."
  echo "[$(stamp)] NOTE agent=${AGENT_NAME} mode=run tanpa --prompt, pakai prompt health-check default"
fi

payload="$(python3 -c 'import json,sys; print(json.dumps({"model": sys.argv[1], "messages": [{"role": "user", "content": sys.argv[2]}]}))' "$MODEL" "$PROMPT")"
status="$(curl -sS -o "$work_file" -w '%{http_code}' \
  -H "Authorization: Bearer ${TERA_ROUTER_API_KEY}" \
  -H "Content-Type: application/json" \
  -d "$payload" \
  "${BASE_URL}/chat/completions")"
if [[ "$status" != "200" ]]; then
  echo "[$(stamp)] FAIL agent=${AGENT_NAME} model=${MODEL} POST /chat/completions http=${status}" >&2
  exit 1
fi
python3 - "$work_file" <<'PY'
import json
import sys

with open(sys.argv[1], encoding="utf-8") as handle:
    data = json.load(handle)
choices = data.get("choices") or []
if not choices:
    raise SystemExit("FAIL agent response has no choices")
message = choices[0].get("message", {}).get("content", "")
print(message)
PY
