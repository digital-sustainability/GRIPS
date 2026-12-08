#!/usr/bin/env bash
# Run the published 13-sector, 8-strategy matrix using the existing bundle API.
# Use DRY_RUN=1 to materialize the requests without a server or API credentials.
set -euo pipefail

SECTORS="${SECTORS:-bau_areal bau_hochbau bau_tiefbau_und_infrastruktur beleuchtung_und_elektrische_geraete druckdienstleistungen ernaehrung gruenraeume it_software kommunikations_und_informationstechnik moebel papier_und_schreibwaren strassenverkehr strom}"
STRATEGIES="${STRATEGIES:-standard experimental cot_topdown cot_bottomup tot_dfs tot_bfs tot_bfs_reverse tot_bfs_bundled}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BASE_CONFIG="${BASE_CONFIG:-$SCRIPT_DIR/experiment-base.json}"
OUT_ROOT="${OUT_ROOT:-$SCRIPT_DIR/../../experiment-bundles}"
DRY_RUN="${DRY_RUN:-0}"
DELAY="${DELAY:-5}"

export BACKEND_URL="${BACKEND_URL:-http://localhost:5002}"
export ADMIN_USER="${ADMIN_USER:-admin}"
export ADMIN_PASS="${ADMIN_PASS:-}"
export TOTP_SECRET="${TOTP_SECRET:-}"

[[ -f "$BASE_CONFIG" ]] || { echo "Base config not found: $BASE_CONFIG" >&2; exit 1; }

# Human-readable display name for a sector id (for the config "name" field).
# Falls back to the id itself for anything not listed.
sector_name() {
  case "$1" in
    moebel)                              echo "Möbel" ;;
    strom)                               echo "Strom" ;;
    it_software)                         echo "IT Software" ;;
    gruenraeume)                         echo "Grünräume" ;;
    papier_und_schreibwaren)             echo "Papier und Schreibwaren" ;;
    strassenverkehr)                     echo "Straßenverkehr" ;;
    druckdienstleistungen)               echo "Druckdienstleistungen" ;;
    beleuchtung_und_elektrische_geraete) echo "Beleuchtung und elektrische Geräte" ;;
    bau_hochbau)                         echo "Bau Hochbau" ;;
    bau_areal)                           echo "Bau Areal" ;;
    bau_tiefbau_und_infrastruktur)       echo "Bau Tiefbau und Infrastruktur" ;;
    ernaehrung)                          echo "Ernährung" ;;
    produktuebergreifende_kriterien)     echo "Produktübergreifende Kriterien" ;;
    kommunikations_und_informationstechnik) echo "Kommunikations- und Informationstechnik" ;;
    *)                                   echo "$1" ;;
  esac
}

# Human-readable label for a strategy (for the config "name" field).
strategy_label() {
  case "$1" in
    standard)         echo "Standard" ;;
    experimental)     echo "Reduced" ;;
    tot_dfs)          echo "TOT DFS" ;;
    tot_bfs)          echo "TOT BFS" ;;
    tot_bfs_bundled)  echo "TOT BFS Bundled" ;;
    tot_bfs_reverse)  echo "TOT BFS Reverse" ;;
    cot_topdown)      echo "COT Topdown" ;;
    cot_bottomup)     echo "COT Bottomup" ;;
    *)                echo "$1" ;;
  esac
}

read -r -a SECTOR_ARR   <<< "$SECTORS"
read -r -a STRATEGY_ARR <<< "$STRATEGIES"

TMP_DIR=$(mktemp -d)
trap 'rm -rf "$TMP_DIR"' EXIT

total=$(( ${#SECTOR_ARR[@]} * ${#STRATEGY_ARR[@]} ))
done=0
FAILURES=()   # "sector·strategy" entries for runs that errored (batch continues)

echo "Batch: ${#SECTOR_ARR[@]} sectors × ${#STRATEGY_ARR[@]} pipelines = $total runs"
echo "  sectors    : ${SECTOR_ARR[*]}"
echo "  strategies : ${STRATEGY_ARR[*]}"
echo "  base config: $BASE_CONFIG"

for sector_id in "${SECTOR_ARR[@]}"; do
  sector_name="$(sector_name "$sector_id")"
  out_dir="$OUT_ROOT/$sector_id"
  mkdir -p "$out_dir"

  echo
  echo "════════════════════════════════════════════════════════════════"
  echo "▶ Sector: $sector_id ($sector_name) → $out_dir"
  echo "════════════════════════════════════════════════════════════════"

  for strategy in "${STRATEGY_ARR[@]}"; do
    done=$(( done + 1 ))
    strat_label="$(strategy_label "$strategy")"
    tmp="$TMP_DIR/${sector_id}__${strategy}.json"
    if [[ "$DRY_RUN" == 1 ]]; then
      tmp="$out_dir/$strategy.json"
    fi

    echo
    echo "── [$done/$total] $sector_id · $strategy ─────────────────"

    # A single run failing (config build or the pipeline call) must not abort
    # the whole batch — record it and move on. `|| status=$?` keeps set -e happy.
    status=0
    {
      STRATEGY="$strategy" SID="$sector_id" SNAME="$sector_name" \
      STRAT_LABEL="$strat_label" BASE_CONFIG="$BASE_CONFIG" \
      python3 - "$tmp" <<'PY' &&
import json, os, sys
# Start from the shared base config, then stamp in only the per-run fields.
with open(os.environ["BASE_CONFIG"], encoding="utf-8") as f:
    cfg = json.load(f)
if os.environ.get("PROMPT_TEMPLATE_ID"):
    cfg["prompt_template_id"] = os.environ["PROMPT_TEMPLATE_ID"]
cfg["name"] = f"{os.environ['STRAT_LABEL']} Pipeline {os.environ['SNAME']}"
cfg["sector_id"] = os.environ["SID"]
cfg["notes"] = os.environ["STRATEGY"]
cfg.setdefault("config", {}).setdefault("overrides", {})["generator_strategy"] = os.environ["STRATEGY"]
with open(sys.argv[1], "w", encoding="utf-8") as f:
    json.dump(cfg, f, ensure_ascii=False, indent=2)
PY
      { [[ "$DRY_RUN" == 1 ]] || "$SCRIPT_DIR/run-experiment.sh" --CONFIG "$tmp" --OUT_DIR "$out_dir"; }
    } || status=$?

    if [[ "$status" -ne 0 ]]; then
      echo "✗ FAILED (exit $status): $sector_id · $strategy — continuing" >&2
      FAILURES+=("${sector_id} / ${strategy} (exit ${status})")
    fi

    if [[ "$DRY_RUN" != 1 && "$done" -lt "$total" ]]; then
      echo "↻ Sleeping ${DELAY}s before next run..."
      sleep "$DELAY"
    fi
  done
done

echo
succeeded=$(( total - ${#FAILURES[@]} ))
echo "Done: $succeeded/$total succeeded → $OUT_ROOT"
if [[ ${#FAILURES[@]} -gt 0 ]]; then
  echo "✗ ${#FAILURES[@]} failed:"
  for f in "${FAILURES[@]}"; do echo "    - $f"; done
  exit 1
fi
echo "✓ All $total experiments complete"
