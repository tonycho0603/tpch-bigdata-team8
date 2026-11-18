#!/usr/bin/env bash
# One-time setup: JDK 17, Python venv with PySpark, and the TPC-H dbgen binary.
# Works on macOS (Homebrew) and Ubuntu (e.g. a Vessl workspace).
set -euo pipefail
cd "$(dirname "$0")/.."

# 1. JDK 17 (Spark 4.0 supports Java 17/21, not newer)
if [[ "$(uname)" == "Darwin" ]]; then
  brew list openjdk@17 >/dev/null 2>&1 || brew install openjdk@17
else
  dpkg -s openjdk-17-jdk-headless >/dev/null 2>&1 || {
    sudo apt-get update && sudo apt-get install -y openjdk-17-jdk-headless build-essential git
  }
fi

# 2. Python venv + PySpark
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q -r requirements.txt

# 3. dbgen
if [ ! -d tools/tpch-dbgen ]; then
  git clone --depth 1 https://github.com/electrum/tpch-dbgen.git tools/tpch-dbgen
fi
make -s -C tools/tpch-dbgen

echo "Setup done. Run:  source scripts/env.sh"
