#!/usr/bin/env bash
# End-to-end experiment runner for thesis workflow.
#
# Logs in (with 2FA), POSTs an experiment config, and writes the returned
# ZIP to disk. Equivalent to the manual flow:
#   Frontend: configure scenario → run pipeline → download generated JSON
#           → run evaluation → download evaluation JSON
#           → copy tot_tree.html from rag_pipeline/data/outputs/<run>/
#
# Usage:
#   ./misc/run-experiment.sh <TOTP> [--CONFIG <path>] [--BACKEND_URL <url>]
#                                   [--ADMIN_USER <user>] [--ADMIN_PASS <pass>]
#                                   [--OUT_DIR <dir>]
#
# All flags can also be set via env vars: ADMIN_USER, ADMIN_PASS,
# CONFIG, BACKEND_URL, OUT_DIR. CLI flags take precedence over env vars.
# The first positional argument is taken as TOTP unless the TOTP env var
# is already set. Set TOTP_SECRET=<base32-secret> to auto-generate the
# TOTP code so no manual input is needed.

set -euo pipefail

BACKEND_URL="${BACKEND_URL:-http://localhost:5002}"
ADMIN_USER="${ADMIN_USER:-admin}"
ADMIN_PASS="${ADMIN_PASS:-}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONFIG="${CONFIG:-$SCRIPT_DIR/experiment-base.json}"
OUT_DIR="${OUT_DIR:-./experiment-bundles}"
TOTP="${TOTP:-}"
TOTP_SECRET="${TOTP_SECRET:-}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --CONFIG)      CONFIG="$2";      shift 2 ;;
    --BACKEND_URL) BACKEND_URL="$2"; shift 2 ;;
    --ADMIN_USER)  ADMIN_USER="$2";  shift 2 ;;
    --ADMIN_PASS)  ADMIN_PASS="$2";  shift 2 ;;
    --OUT_DIR)     OUT_DIR="$2";     shift 2 ;;
    --*)           echo "Unknown flag: $1" >&2; exit 1 ;;
    *)             [[ -z "$TOTP" ]] && TOTP="$1" || { echo "Unexpected argument: $1" >&2; exit 1; }; shift ;;
  esac
done

: "${ADMIN_PASS:?Set ADMIN_PASS (the same value used when starting the backend)}"
mkdir -p "$OUT_DIR"
LOGIN_PAYLOAD=$(LOGIN_USER="$ADMIN_USER" LOGIN_PASSWORD="$ADMIN_PASS" python3 -c 'import json, os; print(json.dumps({"username": os.environ["LOGIN_USER"], "password": os.environ["LOGIN_PASSWORD"]}))')

echo "→ Logging in as $ADMIN_USER"
LOGIN=$(curl -sS -X POST "$BACKEND_URL/api/auth/login" \
  -H 'Content-Type: application/json' \
  -d "$LOGIN_PAYLOAD")

# Response shapes:
#   No 2FA       → {"status":"success","data":{"access_token":"...", ...}}
#   2FA required → {"status":"2fa_required","data":{"challenge_token":"..."}}
ACCESS=$(echo "$LOGIN"   | python3 -c "import sys,json; d=json.load(sys.stdin); print((d.get('data') or {}).get('access_token') or '')")
CHALLENGE=$(echo "$LOGIN" | python3 -c "import sys,json; d=json.load(sys.stdin); print((d.get('data') or {}).get('challenge_token') or '')")

if [[ -z "$ACCESS" && -n "$CHALLENGE" ]]; then
  if [[ -z "$TOTP" && -n "$TOTP_SECRET" ]]; then
    TOTP=$(TOTP_SECRET="$TOTP_SECRET" python3 -c "
import os, hmac, hashlib, base64, time, struct
s = base64.b32decode(os.environ['TOTP_SECRET'], casefold=True)
t = struct.pack('>Q', int(time.time()) // 30)
h = hmac.new(s, t, hashlib.sha1).digest()
o = h[19] & 0xf
print(f'{(struct.unpack(\">I\", h[o:o+4])[0] & 0x7fffffff) % 1000000:06d}')
")
  fi
  : "${TOTP:?2FA enrolled — set TOTP=<6-digit code> or TOTP_SECRET=<base32-secret>}"
  echo "→ Completing 2FA"
  VERIFY=$(curl -sS -X POST "$BACKEND_URL/api/auth/verify-2fa" \
    -H 'Content-Type: application/json' \
    -d "{\"challenge_token\":\"$CHALLENGE\",\"totp_code\":\"$TOTP\"}")
  ACCESS=$(echo "$VERIFY" | python3 -c "import sys,json; d=json.load(sys.stdin); print((d.get('data') or {}).get('access_token') or '')")
  [[ -n "$ACCESS" ]] || { echo "2FA verification failed: $VERIFY" >&2; exit 1; }
fi

[[ -n "$ACCESS" ]] || { echo "Login failed. Check the admin credentials." >&2; exit 1; }

TS=$(date -u +%Y%m%d_%H%M%S)
EXP_NAME=$(python3 - "$CONFIG" <<'EOF' | tr ' /' '__' | tr -cd '[:alnum:]_-'
import json, sys
print(json.load(open(sys.argv[1])).get('name', 'experiment'))
EOF
)
OUT_FILE="$OUT_DIR/${EXP_NAME}-$TS.zip"

echo "→ Running experiment (this can take 5–15 min for ToT runs)"
curl -fsS -X POST "$BACKEND_URL/api/experiments/run" \
  -H "Authorization: Bearer $ACCESS" \
  -H 'Content-Type: application/json' \
  --max-time 3600 \
  --data-binary "@$CONFIG" \
  -D "$OUT_FILE.headers" \
  -o "$OUT_FILE"

echo "✓ Wrote $OUT_FILE"
grep -i '^X-Experiment-' "$OUT_FILE.headers" || true
