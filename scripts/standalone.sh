#!/usr/bin/env bash
# Spark Standalone cluster on this machine: 1 master + N workers, each worker a separate JVM.
#   usage: scripts/standalone.sh start|stop|status
#   env:   WORKERS (default 4), WORKER_CORES (4), WORKER_MEMORY (12g)
# Master: spark://127.0.0.1:7077, web UI http://127.0.0.1:8080 (workers 8081..).
# Executors are sized per application (run_queries.py --conf spark.executor.*), so the
# number of executors an app gets is spark.cores.max / spark.executor.cores.
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/env.sh
export SPARK_HOME
SPARK_HOME="$(python -c 'import pyspark, os; print(os.path.dirname(pyspark.__file__))')"
export SPARK_LOCAL_IP=127.0.0.1
export SPARK_LOCAL_DIRS="$M2_ROOT/spark-work/local"          # shuffle + spill files
RUN="$M2_ROOT/spark-work"; mkdir -p "$RUN/logs" "$RUN/work" "$SPARK_LOCAL_DIRS"
WORKERS=${WORKERS:-4} WORKER_CORES=${WORKER_CORES:-4} WORKER_MEMORY=${WORKER_MEMORY:-12g}
MASTER=spark://127.0.0.1:7077
LOG4J="-Dlog4j2.configurationFile=file:$M2_ROOT/conf/log4j2.properties"

start_daemon() {   # start_daemon <name> <class> <args...>
  local name=$1; shift
  SPARK_DAEMON_JAVA_OPTS="$LOG4J" nohup "$SPARK_HOME/bin/spark-class" "$@" \
    > "$RUN/logs/$name.log" 2>&1 &
  echo $! > "$RUN/$name.pid"
}

case ${1:-status} in
  start)
    start_daemon master org.apache.spark.deploy.master.Master \
      --host 127.0.0.1 --port 7077 --webui-port 8080
    until curl -sf http://127.0.0.1:8080/json/ > /dev/null; do sleep 1; done
    for i in $(seq 1 "$WORKERS"); do
      start_daemon "worker$i" org.apache.spark.deploy.worker.Worker \
        --host 127.0.0.1 --cores "$WORKER_CORES" --memory "$WORKER_MEMORY" \
        --webui-port $((8080 + i)) --work-dir "$RUN/work" "$MASTER"
    done
    until [ "$(curl -s http://127.0.0.1:8080/json/ | python -c 'import json,sys; print(sum(w["state"]=="ALIVE" for w in json.load(sys.stdin)["workers"]))')" -ge "$WORKERS" ]; do sleep 1; done
    "$0" status ;;
  stop)
    for f in "$RUN"/worker*.pid "$RUN"/master.pid; do
      [ -f "$f" ] && { kill "$(cat "$f")" 2>/dev/null || true; rm -f "$f"; }
    done
    echo "stopped" ;;
  status)
    curl -s http://127.0.0.1:8080/json/ | python -c '
import json, sys
m = json.load(sys.stdin)
print("master", m["url"], m["status"] + ":", len(m["workers"]), "workers,", m["cores"], "cores,", m["memory"] // 1024, "g")
for w in m["workers"]:
    print("  ", w["id"], w["state"], "cores=%d mem=%dg" % (w["cores"], w["memory"] // 1024))' \
      2>/dev/null || echo "master not running" ;;
  *) echo "usage: $0 start|stop|status"; exit 1 ;;
esac
