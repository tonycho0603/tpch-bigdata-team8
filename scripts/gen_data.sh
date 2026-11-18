#!/usr/bin/env bash
# Generate TPC-H data with dbgen.
#   usage: scripts/gen_data.sh <SF> [chunks]
# Output: data/sf<SF>/<table>/<table>.tbl[.N]  (one directory per table, so Spark
# can read chunked files as a single table).
# chunks > 1 runs dbgen in parallel (-C/-S); default = number of CPU cores for SF >= 10.
set -euo pipefail
cd "$(dirname "$0")/.."

SF=${1:?usage: gen_data.sh <SF> [chunks]}
NCPU=$(getconf _NPROCESSORS_ONLN)
if [ -n "${2:-}" ]; then CHUNKS=$2
elif awk "BEGIN{exit !($SF >= 10)}"; then CHUNKS=$NCPU
else CHUNKS=1; fi

DBGEN_DIR="$PWD/tools/tpch-dbgen"
OUT="$PWD/data/sf$SF"
TABLES="lineitem orders customer part partsupp supplier nation region"

rm -rf "$OUT" && mkdir -p "$OUT"
export DSS_PATH="$OUT" DSS_CONFIG="$DBGEN_DIR"

echo "Generating SF=$SF with $CHUNKS chunk(s) into $OUT"
start=$(date +%s)
if [ "$CHUNKS" -eq 1 ]; then
  "$DBGEN_DIR/dbgen" -q -f -s "$SF"
else
  for i in $(seq 1 "$CHUNKS"); do
    "$DBGEN_DIR/dbgen" -q -f -s "$SF" -C "$CHUNKS" -S "$i" &
  done
  wait
fi

for t in $TABLES; do
  mkdir -p "$OUT/$t"
  mv "$OUT"/"$t".tbl* "$OUT/$t/"
done
echo "Done in $(( $(date +%s) - start ))s"
du -sh "$OUT"/* | sort -h
