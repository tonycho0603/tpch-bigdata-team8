#!/usr/bin/env bash
# Follow-up to the v2 memory experiment (2026-10-28): a third stable level (3g) and a
# reproducibility check of the 2g failures (parquet/text Q18 ran out of heap once each).
set -uo pipefail
cd "$(dirname "$0")/.."
source scripts/env.sh
export TPCH_RESULT_SUFFIX=_v2
RESULTS="results/${TPCH_STORAGE}_v2"
while pgrep -f "scripts/v2_all.sh" > /dev/null; do sleep 20; done
run() {   # run <tag> <mem> <layout> <queries>
  if ! caffeinate -i python src/run_queries.py --master spark://127.0.0.1:7077 --driver-memory 4g \
       --tag "$1" --sf 100 --layout "$3" --queries "$4" --runs 3 \
       --conf spark.sql.autoBroadcastJoinThreshold=64MB \
       --conf spark.sql.legacy.bucketedTableScan.outputOrdering=true \
       --conf spark.executor.cores=4 --conf spark.cores.max=16 --conf spark.executor.memory="$2" \
       >> logs/v2_mem.log 2>&1; then
    echo "$(date '+%FT%T'),$1,\"$2 $3 $4\"" >> "$RESULTS/failures.csv"
    echo "FAILED: $1 $2 $3 $4"
  fi
}
echo "=== mem extra start $(date '+%F %T')"
for q in q1 q5 q18; do run emem3g 3g parquet "$q"; run emem3g 3g bucketed "$q"; done
run emem3g 3g text q18
for i in 1 2; do run "emem2g_retry$i" 2g parquet q18; run "emem2g_retry$i" 2g text q18; done
echo "=== mem extra done $(date '+%F %T')"
