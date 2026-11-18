#!/usr/bin/env bash
# Detached follow-up to the scale sweep: survives the ssh/Claude session closing.
#   nohup scripts/after_sweep.sh > logs/after_sweep.log 2>&1 &
# 1. waits for the running sweep (run_all.sh) to exit
# 2. re-runs any SF100 layout whose 15 "scale" rows are incomplete (tables are already loaded)
# 3. runs scripts/experiments.sh (plans, memory, cores)
set -uo pipefail
cd "$(dirname "$0")/.."
source scripts/env.sh
CSV="results/${TPCH_STORAGE}/timings.csv"

echo "=== waiting for sweep $(date '+%F %T')"
while pgrep -f "scripts/run_all.sh" > /dev/null; do sleep 30; done
echo "=== sweep finished $(date '+%F %T')"

# the sweep at 8g left SF30 rows tagged mem8g; rename so they don't mix with the memory experiment
sed -i '' 's/,mem8g,/,sweep8g,/' "$CSV"

for layout in text parquet bucketed; do
  n=$(awk -F, -v l="$layout" '$2=="scale" && $3=="100" && $4==l' "$CSV" | wc -l | tr -d ' ')
  if [ "$n" -lt 15 ]; then
    echo "=== SF100 $layout incomplete ($n/15) -> re-run"
    # drop the partial rows so every layout has exactly one complete set
    awk -F, -v l="$layout" '!($2=="scale" && $3=="100" && $4==l)' "$CSV" > "$CSV.tmp" && mv "$CSV.tmp" "$CSV"
    caffeinate -i python src/run_queries.py --sf 100 --layout "$layout" --runs 5 --tag scale \
      --driver-memory 32g >> logs/sf100.log 2>&1 || echo "FAILED: SF100 $layout"
  fi
done

caffeinate -i scripts/experiments.sh
echo "=== all experiments done $(date '+%F %T')"
