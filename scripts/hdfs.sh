#!/usr/bin/env bash
# Single-node HDFS (1 NameNode + 1 DataNode, replication 1), started without ssh.
#   usage: scripts/hdfs.sh start|stop|status|format
# `format` wipes HDFS (hdfs/namenode, hdfs/datanode) and is needed only once.
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/env.sh

case "${1:?usage: hdfs.sh start|stop|status|format}" in
  format)
    rm -rf hdfs/namenode hdfs/datanode
    hdfs namenode -format -nonInteractive -force ;;
  start)
    hdfs --daemon start namenode
    hdfs --daemon start datanode
    hdfs dfsadmin -safemode wait
    hdfs dfs -mkdir -p /tpch /warehouse
    hdfs dfsadmin -report | grep -E "Live datanodes|Configured Capacity" ;;
  stop)
    hdfs --daemon stop datanode || true
    hdfs --daemon stop namenode || true ;;
  status)
    hdfs dfsadmin -report | head -12
    hdfs dfs -du -h / ;;
  *) echo "unknown command: $1" >&2; exit 1 ;;
esac
