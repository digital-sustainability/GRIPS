#!/usr/bin/env bash
# Seed ground-truth PDF documents for all 14 sectors.
# Requires: the full stack running (backend + RAG pipeline).
#
# Usage:
#   ./misc/seed-sector-documents.sh                        # default admin creds
#   ./misc/seed-sector-documents.sh <username> <password>   # custom creds
#
# The script:
#  1. Logs in to get a JWT token
#  2. For each sector, checks existing documents
#  3. Uploads any PDFs not already present (by filename match)

set -euo pipefail

API_URL="${API_URL:-http://localhost:5002}"
USERNAME="${1:-admin}"
PASSWORD="${2:-${ADMIN_PASS:-}}"

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
LITERATURE_BASE="${LITERATURE_BASE:?Set LITERATURE_BASE to the corpus directory}"

if [ ! -d "$LITERATURE_BASE" ]; then
  echo "ERROR: literature directory not found at $LITERATURE_BASE" >&2
  exit 1
fi

# Mapping: "folder_name|sector_id" pairs
MAPPINGS="
WDG_1-Product_Independent_Criteria|produktuebergreifende_kriterien
WDG_2-Food|ernaehrung
WDG_3-Furniture|moebel
WDG_4-Road_Transport|strassenverkehr
WDG_5-Print_Services|druckdienstleistungen
WDG_6-Light_Elect_Appl|beleuchtung_und_elektrische_geraete
WDG_7-Info_Com_Tech|kommunikations_und_informationstechnik
WDG_8-Construction_Buildings|bau_hochbau
WDG_9-Construction_Civil_Engineering_Infrastructure|bau_tiefbau_und_infrastruktur
WDG_10-Construction_Area|bau_areal
WDG_11-Electricity|strom
WDG_12-IT_Software|it_software
WDG_13-Green_Spaces|gruenraeume
WDG_14-Paper_Stationery|papier_und_schreibwaren
"

: "${PASSWORD:?Set ADMIN_PASS or pass the password as the second argument}"
LOGIN_PAYLOAD=$(LOGIN_USER="$USERNAME" LOGIN_PASSWORD="$PASSWORD" python3 -c 'import json, os; print(json.dumps({"username": os.environ["LOGIN_USER"], "password": os.environ["LOGIN_PASSWORD"]}))')
echo "==> Logging in as $USERNAME ..."
LOGIN_RESPONSE=$(curl -s -X POST "$API_URL/api/auth/login" \
  -H "Content-Type: application/json" \
  -d "$LOGIN_PAYLOAD")

LOGIN_STATUS=$(echo "$LOGIN_RESPONSE" | python3 -c "import sys,json; print(json.load(sys.stdin).get('status',''))" 2>/dev/null)

if [ -z "$LOGIN_STATUS" ]; then
  echo "ERROR: could not reach backend at $API_URL" >&2
  exit 1
fi

if [ "$LOGIN_STATUS" = "2fa_required" ]; then
  CHALLENGE=$(echo "$LOGIN_RESPONSE" | python3 -c "import sys,json; print(json.load(sys.stdin)['data']['challenge_token'])")
  echo -n "    2FA code: "
  read -r TOTP_CODE
  VERIFY_RESPONSE=$(curl -s -X POST "$API_URL/api/auth/verify-2fa" \
    -H "Content-Type: application/json" \
    -d "{\"challenge_token\":\"$CHALLENGE\",\"totp_code\":\"$TOTP_CODE\"}")
  TOKEN=$(echo "$VERIFY_RESPONSE" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('data',{}).get('access_token',''))" 2>/dev/null)
  if [ -z "$TOKEN" ]; then
    echo "ERROR: 2FA verification failed: $VERIFY_RESPONSE" >&2
    exit 1
  fi
elif [ "$LOGIN_STATUS" = "success" ]; then
  TOKEN=$(echo "$LOGIN_RESPONSE" | python3 -c "import sys,json; print(json.load(sys.stdin)['data']['access_token'])")
else
  echo "ERROR: login failed: $LOGIN_RESPONSE" >&2
  exit 1
fi

echo "    Logged in."

TOTAL_UPLOADED=0
TOTAL_SKIPPED=0

FAILED=0
while IFS='|' read -r folder sector_id; do
  # Skip empty lines
  [ -z "$folder" ] && continue

  sources_dir="$LITERATURE_BASE/$folder/sources"

  if [ ! -d "$sources_dir" ]; then
    echo "--- $sector_id: no sources/ directory, skipping"
    continue
  fi

  # Get existing document filenames for this sector
  existing=$(curl -s -H "Authorization: Bearer $TOKEN" \
    "$API_URL/api/sectors/$sector_id/documents" \
    | python3 -c "
import sys, json
docs = json.load(sys.stdin).get('data', {}).get('documents', [])
for d in docs:
    print(d['file_name'])
" 2>/dev/null || true)

  echo "=== $sector_id ($folder) ==="

  for pdf in "$sources_dir"/*.pdf; do
    [ -f "$pdf" ] || continue
    fname="$(basename "$pdf")"

    # Skip if already uploaded
    if echo "$existing" | grep -qxF "$fname"; then
      echo "    SKIP (exists): $fname"
      continue
    fi

    echo -n "    Uploading: $fname ... "
    status=$(curl -s -o /dev/null -w "%{http_code}" \
      -H "Authorization: Bearer $TOKEN" \
      -F "files=@$pdf" \
      "$API_URL/api/sectors/$sector_id/documents")

    if [ "$status" = "201" ]; then
      echo "OK"
    else
      echo "FAILED (HTTP $status)" >&2
      FAILED=1
    fi
  done
done <<< "$MAPPINGS"

if [[ "$FAILED" -ne 0 ]]; then
  exit 1
fi
echo ""
echo "Done seeding sector documents."
