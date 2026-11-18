#!/usr/bin/env bash
# End-to-end pipeline for one scale factor:
#   dbgen -> register text tables -> Parquet / bucketed Parquet -> run queries on each layout
#   usage: scripts/run_all.sh <SF> [extra run_queries.py args, e.g. --runs 5 --tag sf10]
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/env.sh

SF=${1:?usage: run_all.sh <SF> [run_queries args]}
shift

[ -d "data/sf$SF/lineitem" ] || scripts/gen_data.sh "$SF"

if [ "${TPCH_STORAGE:-local}" = "hdfs" ] && ! hdfs dfs -test -d "/tpch/sf$SF/lineitem"; then
  echo "### upload sf=$SF to HDFS"
  start=$(date +%s)
  hdfs dfs -rm -r -f -skipTrash "/tpch/sf$SF"
  hdfs dfs -put "data/sf$SF" "/tpch/sf$SF"
  echo "uploaded in $(( $(date +%s) - start ))s"
fi

# SKIP_LOAD=1 reuses tables that are already loaded (e.g. when re-running queries only)
if [ "${SKIP_LOAD:-0}" != "1" ]; then
  for layout in text parquet bucketed; do
    echo "### load  sf=$SF layout=$layout"
    python src/load_tables.py --sf "$SF" --layout "$layout"
  done
fi
for layout in text parquet bucketed; do
  echo "### query sf=$SF layout=$layout"
  python src/run_queries.py --sf "$SF" --layout "$layout" "$@"
done
