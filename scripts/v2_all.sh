#!/usr/bin/env bash
# Design v2 (2026-10-28): the same tables, run on a Spark Standalone cluster with the tuned settings.
#   usage: scripts/v2_all.sh [main] [plans] [executors] [memory]   (default: all)
# Results go to results/hdfs_v2/ (v1 = results/hdfs/, local[*] + Spark defaults, kept as the baseline).
#
#   cluster : 4 workers x (4 cores, 12g) on this machine, see scripts/standalone.sh
#   app     : 4 executors x (4 cores, 8g) = 16 cores / 32g heap (same totals as v1's local[16] + 32g driver),
#             driver 4g (it only plans, collects the small results and builds broadcasts)
#   tuning  : broadcast threshold 64MB, bucketed scans keep their sortBy order (see scripts/tuning*.sh)
#
#   main      : SF 1/10/30/100 x text/parquet/bucketed x Q1/Q5/Q18, 5 runs        tag=v2
#   plans     : final plans at SF 1/10/30/100 with the v2 settings               -> plans_v2/
#   executors : SF30, SF100 x parquet/bucketed, 1/2/4 executors (4 cores each), 3 runs   tag=exec<N>
#   memory    : SF100, executor memory 1/2/4g (x4 executors), parquet/bucketed all + text Q18, 3 runs   tag=emem<N>g
set -uo pipefail
cd "$(dirname "$0")/.."
source scripts/env.sh
export TPCH_RESULT_SUFFIX=_v2
RESULTS="results/${TPCH_STORAGE}_v2"; mkdir -p "$RESULTS" logs
MASTER=spark://127.0.0.1:7077
TUNING=(--conf spark.sql.autoBroadcastJoinThreshold=64MB
        --conf spark.sql.legacy.bucketedTableScan.outputOrdering=true)

app() {   # app <executors> <executor memory> -> executor sizing flags
  echo "--conf spark.executor.cores=4 --conf spark.cores.max=$((4 * $1)) --conf spark.executor.memory=$2"
}
run() {   # run <tag> <log> <run_queries args...>
  local tag=$1 log=$2; shift 2
  if ! caffeinate -i python src/run_queries.py --master "$MASTER" --driver-memory 4g \
       --tag "$tag" "${TUNING[@]}" "$@" >> "logs/$log" 2>&1; then
    [ -f "$RESULTS/failures.csv" ] || echo "timestamp,tag,args" > "$RESULTS/failures.csv"
    echo "$(date '+%FT%T'),$tag,\"$*\"" >> "$RESULTS/failures.csv"
    echo "FAILED: $tag $*"
  fi
}

scripts/standalone.sh status | grep -q ALIVE || scripts/standalone.sh start

for exp in ${*:-main plans executors memory}; do
  echo "=== $exp start $(date '+%F %T')"
  case $exp in
    main)
      for sf in 1 10 30 100; do
        for layout in text parquet bucketed; do
          run v2 v2_main.log --sf "$sf" --layout "$layout" --runs 5 $(app 4 8g)
        done
      done ;;
    plans)
      for sf in 1 10 30 100; do
        caffeinate -i python src/explain_plans.py --sf "$sf" --layouts text,parquet,bucketed \
          --master "$MASTER" --driver-memory 4g --tag v2 "${TUNING[@]}" $(app 4 8g) \
          >> logs/v2_plans.log 2>&1 || echo "FAILED: plans sf=$sf"
      done ;;
    executors)
      for sf in 30 100; do
        for n in 1 2 4; do
          for layout in parquet bucketed; do
            run "exec$n" v2_exec.log --sf "$sf" --layout "$layout" --runs 3 $(app "$n" 8g)
          done
        done
      done ;;
    memory)
      for mem in 1 2 4; do
        for layout in parquet bucketed; do
          for q in q1 q5 q18; do
            run "emem${mem}g" v2_mem.log --sf 100 --layout "$layout" --queries "$q" --runs 3 $(app 4 "${mem}g")
          done
        done
        run "emem${mem}g" v2_mem.log --sf 100 --layout text --queries q18 --runs 3 $(app 4 "${mem}g")
      done ;;
    *) echo "unknown experiment: $exp" ;;
  esac
  echo "=== $exp done $(date '+%F %T')"
done
echo "=== v2 all done $(date '+%F %T')"
