"""Run TPC-H queries against one storage layout and record timings + Spark metrics.

    python src/run_queries.py --sf 1 --layout parquet --queries q1,q5,q18 --runs 3

For every run it records wall-clock time and, from the Spark REST API, the
input bytes, shuffle read/write bytes and spill (memory/disk) of all stages of
that query. These metrics show which resource each query stresses (M1: Q1 -> I/O,
Q5 -> shuffle/network, Q18 -> memory).

Appends to results/timings.csv and writes each query's output to
results/output/. At SF=1 the output is checked against the official answers.
"""
import argparse
import csv
import json
import statistics
import time
import urllib.request
from datetime import datetime

from common import (ANSWER_DIR, LAYOUTS, QUERY_DIR, RESULT_DIR, build_spark,
                    database_name)

STAGE_METRICS = ["inputBytes", "shuffleReadBytes", "shuffleWriteBytes",
                 "memoryBytesSpilled", "diskBytesSpilled", "executorRunTime"]

# Spark settings recorded with every run, so results can be interpreted later
CONF_COLUMNS = {"driverMemory": "spark.driver.memory",
                "shufflePartitions": "spark.sql.shuffle.partitions",
                "aqe": "spark.sql.adaptive.enabled",
                "broadcastThreshold": "spark.sql.autoBroadcastJoinThreshold",
                "executorMemory": "spark.executor.memory",
                "executorCores": "spark.executor.cores",
                "maxCores": "spark.cores.max",
                "bucketOrdering": "spark.sql.legacy.bucketedTableScan.outputOrdering"}


def wait_for_executors(spark, timeout=120):
    """On a standalone cluster, block until all requested executors have registered."""
    conf = spark.sparkContext.getConf()
    if not conf.get("spark.master").startswith("spark://"):
        return
    want = int(conf.get("spark.cores.max")) // int(conf.get("spark.executor.cores"))
    status = spark.sparkContext._jsc.sc().getExecutorMemoryStatus()
    deadline = time.time() + timeout
    while status.size() - 1 < want and time.time() < deadline:   # -1: the driver
        time.sleep(0.5)
        status = spark.sparkContext._jsc.sc().getExecutorMemoryStatus()


def run_settings(spark):
    def conf(key):
        try:
            return spark.conf.get(key)
        except Exception:   # not set (e.g. executor settings in local mode)
            return ""
    settings = {col: conf(key) for col, key in CONF_COLUMNS.items()}
    settings["executors"] = spark.sparkContext._jsc.sc().getExecutorMemoryStatus().size() - 1
    buckets = (spark.sql("DESCRIBE TABLE EXTENDED lineitem")
               .filter("col_name = 'Num Buckets'").first())
    settings["buckets"] = buckets["data_type"] if buckets else ""
    return settings


def rest_get(spark, path):
    sc = spark.sparkContext
    url = f"{sc.uiWebUrl}/api/v1/applications/{sc.applicationId}/{path}"
    with urllib.request.urlopen(url) as resp:
        return json.load(resp)


def stage_metrics(spark, job_group):
    """Sum stage metrics over all jobs of a job group (waits for the listener to catch up)."""
    for _ in range(50):
        jobs = [j for j in rest_get(spark, "jobs") if j.get("jobGroup") == job_group]
        if jobs and all(j["status"] != "RUNNING" for j in jobs):
            break
        time.sleep(0.1)
    totals = dict.fromkeys(STAGE_METRICS, 0)
    stage_ids = {sid for j in jobs for sid in j["stageIds"]}
    for sid in stage_ids:
        for attempt in rest_get(spark, f"stages/{sid}"):
            if attempt["status"] != "COMPLETE":
                continue   # skipped stages (reused shuffle output) did no work
            for m in STAGE_METRICS:
                totals[m] += attempt.get(m, 0)
    return totals, len(stage_ids)


def load_answer(query):
    """Parse an official answer file (pipe separated, header line, padded)."""
    path = ANSWER_DIR / f"{query}.out"
    if not path.exists():
        return None
    lines = [l for l in path.read_text().splitlines() if l.strip()]
    return [[c.strip() for c in l.split("|")] for l in lines[1:]]


def same_value(got, expected):
    try:
        return abs(float(got) - float(expected)) <= 0.01   # answers are rounded to 2 decimals
    except ValueError:
        return str(got).strip() == expected


def validate(rows, query):
    expected = load_answer(query)
    if expected is None:
        return "no-answer"
    got = [[("" if v is None else str(v)) for v in r] for r in rows]
    if len(got) != len(expected):
        return f"FAIL rows {len(got)} != {len(expected)}"
    for g, e in zip(got, expected):
        if len(g) != len(e) or not all(same_value(a, b) for a, b in zip(g, e)):
            return f"FAIL row {g} != {e}"
    return "OK"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sf", required=True)
    ap.add_argument("--layout", required=True, choices=LAYOUTS)
    ap.add_argument("--queries", default="q1,q5,q18")
    ap.add_argument("--runs", type=int, default=3, help="runs per query (1st run = warm-up)")
    ap.add_argument("--master", default="local[*]")
    ap.add_argument("--driver-memory", default="8g")
    ap.add_argument("--shuffle-partitions", type=int, default=None)
    ap.add_argument("--tag", default="", help="free-form label stored with the results")
    ap.add_argument("--conf", action="append", default=[], metavar="KEY=VALUE",
                    help="extra Spark config, e.g. --conf spark.sql.adaptive.enabled=false")
    args = ap.parse_args()

    extra = dict(c.split("=", 1) for c in args.conf)
    db = database_name(args.sf, args.layout)
    spark = build_spark(f"run-sf{args.sf}-{args.layout}", args.master, args.driver_memory,
                        args.shuffle_partitions, extra)
    spark.sql(f"USE {db}")
    wait_for_executors(spark)
    sc = spark.sparkContext
    cores = sc.defaultParallelism
    settings = run_settings(spark)

    out_dir = RESULT_DIR / "output"
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = RESULT_DIR / "timings.csv"
    new_file = not log_path.exists()
    summary = []

    with open(log_path, "a", newline="") as f:
        w = csv.writer(f)
        if new_file:
            w.writerow(["timestamp", "tag", "sf", "layout", "master", "cores", "query", "run",
                        "seconds", "rows", "check", "stages"] + STAGE_METRICS
                       + list(settings))
        for q in args.queries.split(","):
            sql = (QUERY_DIR / f"{q}.sql").read_text()
            times = []
            for run in range(1, args.runs + 1):
                group = f"{q}-run{run}-{time.time_ns()}"
                sc.setJobGroup(group, f"{q} run {run}")
                t0 = time.perf_counter()
                df = spark.sql(sql)
                rows = df.collect()
                secs = time.perf_counter() - t0
                metrics, n_stages = stage_metrics(spark, group)

                check = ""
                if run == 1:
                    with open(out_dir / f"sf{args.sf}_{args.layout}_{q}.csv", "w", newline="") as o:
                        ow = csv.writer(o)
                        ow.writerow(df.columns)
                        ow.writerows(rows)
                    if str(args.sf) == "1":
                        check = validate(rows, q)

                times.append(secs)
                w.writerow([datetime.now().isoformat(timespec="seconds"), args.tag, args.sf,
                            args.layout, args.master, cores, q, run, f"{secs:.3f}", len(rows),
                            check, n_stages] + [metrics[m] for m in STAGE_METRICS]
                           + list(settings.values()))
                f.flush()
                print(f"{q:<4} run {run}: {secs:7.2f}s  rows={len(rows):<4} "
                      f"input={metrics['inputBytes'] / 2**20:8.1f}MB "
                      f"shuffle={metrics['shuffleReadBytes'] / 2**20:7.1f}MB "
                      f"spill={metrics['diskBytesSpilled'] / 2**20:6.1f}MB {check}")
            warm = times[1:] or times
            summary.append((q, statistics.median(warm)))

    print(f"\n[{db}, {args.master}, {cores} cores] median of warm runs:")
    for q, t in summary:
        print(f"  {q:<4} {t:7.2f}s")
    spark.stop()


if __name__ == "__main__":
    main()
