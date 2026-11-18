"""Register the TPC-H tables in the metastore for one storage layout.

    python src/load_tables.py --sf 1 --layout text
    python src/load_tables.py --sf 1 --layout parquet
    python src/load_tables.py --sf 1 --layout bucketed [--buckets 8]

`text` only registers the raw .tbl files (no copy). `parquet` and `bucketed` are
converted from the `text` tables, so load `text` first. Load times and on-disk
sizes are appended to results/load_times.csv.
"""
import argparse
import csv
import math
import time
from datetime import datetime

from common import LAYOUTS, RESULT_DIR, SCHEMAS, build_spark, data_root, database_name

# Tables co-partitioned on the order key in the `bucketed` layout (LINEITEM ⋈ ORDERS)
BUCKET_KEYS = {"lineitem": "l_orderkey", "orders": "o_orderkey"}


def table_size_bytes(spark, table):
    location = (spark.sql(f"DESCRIBE TABLE EXTENDED {table}")
                .filter("col_name = 'Location'").first()["data_type"])
    jvm = spark._jvm
    path = jvm.org.apache.hadoop.fs.Path(location)
    fs = path.getFileSystem(spark._jsc.hadoopConfiguration())
    return fs.getContentSummary(path).getLength()


def create_text_table(spark, db, sf, table):
    path = f"{data_root()}/sf{sf}/{table}"
    # dbgen ends every line with '|', which yields one extra empty field
    spark.sql(f"""
        CREATE TABLE {db}.{table} ({SCHEMAS[table]}, _trailing STRING)
        USING CSV OPTIONS (path '{path}', sep '|', header 'false', dateFormat 'yyyy-MM-dd')
    """)


def create_parquet_table(spark, db, sf, table, buckets=None):
    src = spark.table(f"{database_name(sf, 'text')}.{table}").drop("_trailing")
    key = BUCKET_KEYS.get(table) if buckets else None
    if key:
        # one file per bucket: shuffle into `buckets` partitions by the key first
        (src.repartition(buckets, key)
            .write.format("parquet").bucketBy(buckets, key).sortBy(key)
            .saveAsTable(f"{db}.{table}"))
    else:
        src.write.format("parquet").saveAsTable(f"{db}.{table}")
    spark.sql(f"ANALYZE TABLE {db}.{table} COMPUTE STATISTICS")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sf", required=True, help="scale factor, e.g. 1, 10")
    ap.add_argument("--layout", required=True, choices=LAYOUTS)
    ap.add_argument("--buckets", type=int, default=None,
                    help="bucket count for the bucketed layout (default: max(16, 8*SF))")
    ap.add_argument("--master", default="local[*]")
    # loading is not measured as query performance, so give it enough memory for SF100
    ap.add_argument("--driver-memory", default="32g")
    args = ap.parse_args()

    sf = args.sf
    buckets = None
    if args.layout == "bucketed":
        # at least as many buckets as cores (16 on the Mac Studio), otherwise bucketed
        # scans cannot use every core and look slower than they are
        buckets = args.buckets or max(16, math.ceil(8 * float(sf)))

    spark = build_spark(f"load-sf{sf}-{args.layout}", args.master, args.driver_memory)
    db = database_name(sf, args.layout)
    spark.sql(f"DROP DATABASE IF EXISTS {db} CASCADE")
    spark.sql(f"CREATE DATABASE {db}")

    RESULT_DIR.mkdir(exist_ok=True)
    log_path = RESULT_DIR / "load_times.csv"
    new_file = not log_path.exists()
    with open(log_path, "a", newline="") as f:
        w = csv.writer(f)
        if new_file:
            w.writerow(["timestamp", "sf", "layout", "buckets", "table", "seconds", "bytes"])
        # largest tables first so progress is visible early
        for table in SCHEMAS:
            t0 = time.perf_counter()
            if args.layout == "text":
                create_text_table(spark, db, sf, table)
            else:
                create_parquet_table(spark, db, sf, table, buckets)
            secs = time.perf_counter() - t0
            size = table_size_bytes(spark, f"{db}.{table}")
            w.writerow([datetime.now().isoformat(timespec="seconds"), sf, args.layout,
                        buckets or "", table, f"{secs:.3f}", size])
            print(f"{db}.{table:<9} {secs:7.2f}s  {size / 2**20:9.1f} MB")

    spark.stop()


if __name__ == "__main__":
    main()
