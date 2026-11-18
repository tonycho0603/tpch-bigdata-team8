#!/usr/bin/env bash
# Finish scripts/tuning.sh after it was stopped (2026-10-28 ~19:45). SF100 rows measured
# after the 19:01 network drop were retagged tune_*_invalid and are re-measured here.
# Adds "v2": the candidate final setting (64MB broadcast + bucket sort order used).
set -uo pipefail
cd "$(dirname "$0")/.."
source scripts/env.sh
mkdir -p logs
RESULTS="results/${TPCH_STORAGE:-local}"
run() {
  local name=$1 sf=$2 layout=$3 queries=$4; shift 4
  if ! caffeinate -i python src/run_queries.py --sf "$sf" --layout "$layout" --queries "$queries" \
       --runs 4 --driver-memory 32g --tag "tune_$name" "$@" >> logs/tuning.log 2>&1; then
    echo "$(date '+%FT%T'),tune_$name,\"sf=$sf $layout $queries $*\"" >> "$RESULTS/failures.csv"
    echo "FAILED: tune_$name sf=$sf $layout"
  fi
}
BC64="--conf spark.sql.autoBroadcastJoinThreshold=64MB"
ORD="--conf spark.sql.legacy.bucketedTableScan.outputOrdering=true"
CBO="--conf spark.sql.cbo.enabled=true --conf spark.sql.cbo.joinReorder.enabled=true"
echo "=== resume start $(date '+%F %T')"
run bc256 100 parquet q5,q18 --conf spark.sql.autoBroadcastJoinThreshold=256MB
run cbo   100 parquet q5,q18 $CBO
run q1dbl 100 parquet q1,x_q1_double
run bc64  100 bucketed q5,q18 $BC64
run bc256 100 bucketed q5,q18 --conf spark.sql.autoBroadcastJoinThreshold=256MB
run cbo   100 bucketed q5,q18 $CBO
run q1dbl 100 bucketed q1,x_q1_double
run order 100 bucketed q5,q18 $ORD
for sf in 30 100; do run v2 "$sf" bucketed q1,q5,q18 $BC64 $ORD; run v2 "$sf" parquet q1,q5,q18 $BC64; done
echo "=== resume done $(date '+%F %T')"
