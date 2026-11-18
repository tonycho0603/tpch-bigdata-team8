#!/usr/bin/env bash
# Design-check experiments (2026-10-28): can a Spark setting do better than the current design?
#   usage: scripts/tuning.sh [SF ...]   (default: 30 100) -> timings.csv tag=tune_<name>
#
#   base    : current design (10MB broadcast threshold, no CBO), re-run in the same batch
#   bc64    : broadcast threshold 64MB  (SUPPLIER fits at SF100 -> no shuffle of the big Q5 join result)
#   bc256   : broadcast threshold 256MB (CUSTOMER fits too)
#   cbo     : cost-based join reordering (table-level stats from ANALYZE TABLE)
#   order   : bucketed only - let Spark use the sortBy order of the bucket files (skips the Sort before the join)
#   q1dbl   : Q1 with DECIMAL cast to DOUBLE (analysis query queries/x_q1_double.sql)
set -uo pipefail
cd "$(dirname "$0")/.."
source scripts/env.sh
mkdir -p logs
RESULTS="results/${TPCH_STORAGE:-local}"

run() {   # run <name> <sf> <layout> <queries> [--conf k=v ...]
  local name=$1 sf=$2 layout=$3 queries=$4; shift 4
  if ! caffeinate -i python src/run_queries.py --sf "$sf" --layout "$layout" --queries "$queries" \
       --runs 4 --driver-memory 32g --tag "tune_$name" "$@" >> logs/tuning.log 2>&1; then
    [ -f "$RESULTS/failures.csv" ] || echo "timestamp,tag,args" > "$RESULTS/failures.csv"
    echo "$(date '+%FT%T'),tune_$name,\"sf=$sf $layout $queries $*\"" >> "$RESULTS/failures.csv"
    echo "FAILED: tune_$name sf=$sf $layout"
  fi
}

for sf in ${*:-30 100}; do
  echo "=== SF$sf start $(date '+%F %T')"
  for layout in parquet bucketed; do
    run base  "$sf" "$layout" q5,q18
    run bc64  "$sf" "$layout" q5,q18 --conf spark.sql.autoBroadcastJoinThreshold=64MB
    run bc256 "$sf" "$layout" q5,q18 --conf spark.sql.autoBroadcastJoinThreshold=256MB
    run cbo   "$sf" "$layout" q5,q18 --conf spark.sql.cbo.enabled=true --conf spark.sql.cbo.joinReorder.enabled=true
    run q1dbl "$sf" "$layout" q1,x_q1_double
  done
  run order "$sf" bucketed q5,q18 --conf spark.sql.legacy.bucketedTableScan.outputOrdering=true
  echo "=== SF$sf done $(date '+%F %T')"
done
echo "=== tuning done $(date '+%F %T')"

# final plans of the tuned settings at SF100 (results/<storage>/plans_tune_<name>/)
for spec in "bc64 spark.sql.autoBroadcastJoinThreshold=64MB" "bc256 spark.sql.autoBroadcastJoinThreshold=256MB" \
            "cbo spark.sql.cbo.enabled=true spark.sql.cbo.joinReorder.enabled=true" \
            "order spark.sql.legacy.bucketedTableScan.outputOrdering=true"; do
  set -- $spec; name=$1; shift
  confs=(); for c in "$@"; do confs+=(--conf "$c"); done
  caffeinate -i python src/explain_plans.py --sf 100 --layouts parquet,bucketed --queries q5,q18 \
    --driver-memory 32g --tag "tune_$name" "${confs[@]}" >> logs/tuning.log 2>&1 || echo "FAILED: plans $name"
done
echo "=== tuning plans done $(date '+%F %T')"
