"""Shared settings: TPC-H schemas, paths and the SparkSession builder."""
import os
from pathlib import Path

from pyspark.sql import SparkSession

ROOT = Path(__file__).resolve().parent.parent
QUERY_DIR = ROOT / "queries"
ANSWER_DIR = ROOT / "tools" / "tpch-dbgen" / "answers"   # official SF=1 answers

# Storage layer: "hdfs" (single-node HDFS, see scripts/hdfs.sh) or "local" (local disk).
# Each storage has its own metastore and result directory so the two never mix.
STORAGE = os.environ.get("TPCH_STORAGE", "local")
HDFS_URI = os.environ.get("TPCH_HDFS_URI", "hdfs://localhost:9000")
# TPCH_RESULT_SUFFIX keeps a design version apart, e.g. "_v2" -> results/hdfs_v2 (same tables, same metastore)
RESULT_DIR = ROOT / "results" / (STORAGE + os.environ.get("TPCH_RESULT_SUFFIX", ""))
METASTORE_DIR = ROOT / ("metastore_db" if STORAGE == "local" else f"metastore_{STORAGE}")

# Column types follow the TPC-H abstract types:
# Identifier -> BIGINT, Integer -> INT, Decimal -> DECIMAL(15,2), text -> STRING, Date -> DATE
SCHEMAS = {
    "lineitem": """l_orderkey BIGINT, l_partkey BIGINT, l_suppkey BIGINT, l_linenumber INT,
                   l_quantity DECIMAL(15,2), l_extendedprice DECIMAL(15,2),
                   l_discount DECIMAL(15,2), l_tax DECIMAL(15,2),
                   l_returnflag STRING, l_linestatus STRING,
                   l_shipdate DATE, l_commitdate DATE, l_receiptdate DATE,
                   l_shipinstruct STRING, l_shipmode STRING, l_comment STRING""",
    "orders": """o_orderkey BIGINT, o_custkey BIGINT, o_orderstatus STRING,
                 o_totalprice DECIMAL(15,2), o_orderdate DATE, o_orderpriority STRING,
                 o_clerk STRING, o_shippriority INT, o_comment STRING""",
    "customer": """c_custkey BIGINT, c_name STRING, c_address STRING, c_nationkey BIGINT,
                   c_phone STRING, c_acctbal DECIMAL(15,2), c_mktsegment STRING,
                   c_comment STRING""",
    "part": """p_partkey BIGINT, p_name STRING, p_mfgr STRING, p_brand STRING, p_type STRING,
               p_size INT, p_container STRING, p_retailprice DECIMAL(15,2), p_comment STRING""",
    "partsupp": """ps_partkey BIGINT, ps_suppkey BIGINT, ps_availqty INT,
                   ps_supplycost DECIMAL(15,2), ps_comment STRING""",
    "supplier": """s_suppkey BIGINT, s_name STRING, s_address STRING, s_nationkey BIGINT,
                   s_phone STRING, s_acctbal DECIMAL(15,2), s_comment STRING""",
    "nation": "n_nationkey BIGINT, n_name STRING, n_regionkey BIGINT, n_comment STRING",
    "region": "r_regionkey BIGINT, r_name STRING, r_comment STRING",
}

# Storage layouts compared in Milestone 2/3
#   text     : raw dbgen .tbl files (row-oriented text)          -> baseline
#   parquet  : columnar Parquet + Snappy
#   bucketed : Parquet, with LINEITEM and ORDERS bucketed (co-partitioned) on the order key
LAYOUTS = ("text", "parquet", "bucketed")


def database_name(sf, layout):
    return f"tpch_sf{str(sf).replace('.', '_')}_{layout}"


def data_root():
    """Where the generated .tbl files live (scripts/run_all.sh uploads them for HDFS)."""
    default = f"{HDFS_URI}/tpch" if STORAGE == "hdfs" else f"file:{ROOT / 'data'}"
    return os.environ.get("TPCH_DATA_ROOT", default)


def warehouse_root():
    default = f"{HDFS_URI}/warehouse" if STORAGE == "hdfs" else f"file:{ROOT / 'warehouse'}"
    return os.environ.get("TPCH_WAREHOUSE", default)


def build_spark(app_name, master="local[*]", driver_memory="8g", shuffle_partitions=None,
                extra_conf=None):
    warehouse = warehouse_root()
    event_dir = ROOT / "spark-events"
    event_dir.mkdir(exist_ok=True)

    builder = (
        SparkSession.builder.appName(app_name)
        .master(master)
        .config("spark.driver.memory", driver_memory)
        # bind to loopback: with the default (the host's public IP) a network drop on the
        # Mac Studio broke block transfers inside the single-node setup (2026-10-28 19:01)
        .config("spark.driver.host", os.environ.get("SPARK_LOCAL_IP", "127.0.0.1"))
        .config("spark.driver.bindAddress", os.environ.get("SPARK_LOCAL_IP", "127.0.0.1"))
        .config("spark.sql.warehouse.dir", warehouse)
        .config("spark.hadoop.javax.jdo.option.ConnectionURL",
                f"jdbc:derby:;databaseName={METASTORE_DIR};create=true")
        .config("spark.driver.extraJavaOptions",
                f"-Dderby.system.home={ROOT} "
                f"-Dlog4j2.configurationFile=file:{ROOT / 'conf' / 'log4j2.properties'}")
        .config("spark.eventLog.enabled", "true")
        .config("spark.eventLog.dir", f"file:{event_dir}")
        .config("spark.ui.showConsoleProgress", "false")
        .enableHiveSupport()
    )
    if shuffle_partitions:
        builder = builder.config("spark.sql.shuffle.partitions", str(shuffle_partitions))
    for k, v in (extra_conf or {}).items():
        builder = builder.config(k, v)

    return builder.getOrCreate()
