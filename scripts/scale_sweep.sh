#!/usr/bin/env bash
# Run the full pipeline for several scale factors in a row (keeps the Mac awake).
#   usage: scripts/scale_sweep.sh [SF ...]   (default: 1 10 30 100)
# Logs go to logs/sf<SF>.log; results are appended to results/*.csv with tag "scale".
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p logs

SFS=${*:-"1 10 30 100"}
for sf in $SFS; do
  echo "=== SF=$sf start $(date '+%F %T')"
  start=$(date +%s)
  # 32g: with 8g, Q18 on the text layout ran out of memory at SF30 (results/hdfs/notes.md)
  caffeinate -i scripts/run_all.sh "$sf" --runs 5 --tag scale --driver-memory 32g \
    > "logs/sf$sf.log" 2>&1
  echo "=== SF=$sf done in $(( $(date +%s) - start ))s"
done
echo "=== all done $(date '+%F %T')"
