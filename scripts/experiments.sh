#!/usr/bin/env bash
# M3 experiments on top of the scale sweep (run after scripts/scale_sweep.sh).
#   usage: scripts/experiments.sh [plans] [memory] [cores]   (default: all three)
#
#   plans  : final physical plans of every query/layout at SF 1/10/30/100 -> results/<storage>/plans*
#   memory : SF30, driver memory 4/8/16/32g, all layouts                   -> timings.csv tag=mem<N>g
#   cores  : SF30, local[1/2/4/8/12/16], parquet + bucketed, 32g           -> timings.csv tag=cores<N>
#
# Each query runs in its own Spark process, so an out-of-memory failure of one
# query does not stop the others; failures go to results/<storage>/failures.csv.
set -uo pipefail
cd "$(dirname "$0")/.."
source scripts/env.sh
mkdir -p logs
RESULTS="results/${TPCH_STORAGE:-local}"
mkdir -p "$RESULTS"

run_one() {   # run_one <tag> <log> <run_queries args...>
  local tag=$1 log=$2; shift 2
  if ! caffeinate -i python src/run_queries.py --tag "$tag" "$@" >> "$log" 2>&1; then
    [ -f "$RESULTS/failures.csv" ] || echo "timestamp,tag,args" > "$RESULTS/failures.csv"
    echo "$(date '+%FT%T'),$tag,\"$*\"" >> "$RESULTS/failures.csv"
    echo "FAILED: $tag $*"
  fi
}

EXPS=${*:-"plans memory cores"}

for exp in $EXPS; do
  echo "=== $exp start $(date '+%F %T')"
  case $exp in
    plans)
      for sf in 1 10 30 100; do
        caffeinate -i python src/explain_plans.py --sf "$sf" --layouts text,parquet,bucketed \
          --driver-memory 32g >> logs/plans.log 2>&1 || echo "FAILED: plans sf=$sf"
      done ;;
    memory)
      for mem in 4 8 16 32; do
        for layout in text parquet bucketed; do
          for q in q1 q5 q18; do
            run_one "mem${mem}g" logs/memory.log --sf 30 --layout "$layout" --queries "$q" \
              --runs 3 --driver-memory "${mem}g"
          done
        done
      done ;;
    cores)
      for n in 1 2 4 8 12 16; do
        for layout in parquet bucketed; do
          run_one "cores$n" logs/cores.log --sf 30 --layout "$layout" --runs 3 \
            --master "local[$n]" --driver-memory 32g
        done
      done ;;
    *) echo "unknown experiment: $exp" ;;
  esac
  echo "=== $exp done $(date '+%F %T')"
done
