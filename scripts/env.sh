# Source this file before running anything:  source scripts/env.sh
# Sets JAVA_HOME to a Spark-compatible JDK (17) and activates the venv.

M2_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/.." && pwd)"
export M2_ROOT

if [ -d /opt/homebrew/opt/openjdk@17 ]; then
  export JAVA_HOME=/opt/homebrew/opt/openjdk@17          # macOS (Homebrew)
elif [ -d /usr/lib/jvm/java-17-openjdk-amd64 ]; then
  export JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64    # Ubuntu (Vessl, etc.)
fi
export PATH="$JAVA_HOME/bin:$PATH"

# Hadoop (HDFS storage layer): project-local config in conf/hadoop
if [ -d /opt/homebrew/opt/hadoop/libexec ]; then
  export HADOOP_HOME=/opt/homebrew/opt/hadoop/libexec   # macOS (Homebrew)
elif [ -d /opt/hadoop ]; then
  export HADOOP_HOME=/opt/hadoop                        # Ubuntu (tarball)
fi
if [ -n "${HADOOP_HOME:-}" ]; then
  export HADOOP_CONF_DIR="$M2_ROOT/conf/hadoop"
  export HADOOP_LOG_DIR="$M2_ROOT/hdfs/logs" HADOOP_PID_DIR="$M2_ROOT/hdfs/pids"
  export PATH="$HADOOP_HOME/bin:$PATH"
  export TPCH_STORAGE="${TPCH_STORAGE:-hdfs}"   # TPCH_STORAGE=local to use the local disk
fi

# shellcheck disable=SC1091
source "$M2_ROOT/.venv/bin/activate"
