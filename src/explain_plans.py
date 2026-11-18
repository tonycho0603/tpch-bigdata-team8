"""Run each query once and count the operators in its final (post-AQE) physical plan.

    python src/explain_plans.py --sf 10 --layouts parquet,bucketed --queries q5,q18

Shows how joins were executed (broadcast vs sort-merge), how many shuffles
(Exchange) remained, and whether a scan/shuffle was reused (ReusedExchange).
Full plans are written to results/plans/; a summary row per query is appended
to results/plans.csv.
"""
import argparse
import csv
import re
from datetime import datetime

from common import QUERY_DIR, RESULT_DIR, build_spark, database_name

OPERATORS = ["BroadcastHashJoin", "SortMergeJoin", "ShuffledHashJoin", "BroadcastExchange",
             "ShuffleExchange", "ReusedExchange", "FileScan"]


def final_plan(plan):
    """Drop every "== Initial Plan ==" subtree that AdaptiveSparkPlan prints next to the final one."""
    out, skip = [], None
    for line in plan.splitlines():
        indent = len(line) - len(line.lstrip(" :|+-"))
        if skip is not None and indent >= skip:
            continue
        skip = None
        if "== Initial Plan ==" in line:
            skip = indent
            continue
        out.append(line)
    return "\n".join(out)


def count_ops(plan):
    plan = final_plan(plan)
    counts = {op: len(re.findall(rf"\b{op}\b", plan)) for op in OPERATORS}
    # shuffles print as "Exchange hashpartitioning(...)" / "Exchange SinglePartition"
    counts["ShuffleExchange"] = len(re.findall(r"(?<!Broadcast)(?<!Reused)Exchange \w", plan))
    counts["lineitemScans"] = len(re.findall(r"FileScan \w+ \S*lineitem", plan))
    return counts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sf", required=True)
    ap.add_argument("--layouts", default="parquet,bucketed")
    ap.add_argument("--queries", default="q1,q5,q18")
    ap.add_argument("--driver-memory", default="8g")
    ap.add_argument("--master", default="local[*]")
    ap.add_argument("--tag", default="", help="write to plans_<tag>/ and plans_<tag>.csv instead")
    ap.add_argument("--conf", action="append", default=[], metavar="KEY=VALUE")
    args = ap.parse_args()

    suffix = f"_{args.tag}" if args.tag else ""
    plan_dir = RESULT_DIR / f"plans{suffix}"
    plan_dir.mkdir(parents=True, exist_ok=True)
    log_path = RESULT_DIR / f"plans{suffix}.csv"
    new_file = not log_path.exists()

    extra = dict(kv.split("=", 1) for kv in args.conf)
    spark = build_spark(f"explain-sf{args.sf}", args.master, args.driver_memory, extra_conf=extra)
    with open(log_path, "a", newline="") as f:
        w = csv.writer(f)
        if new_file:
            w.writerow(["timestamp", "sf", "layout", "query"] + OPERATORS + ["lineitemScans"])
        for layout in args.layouts.split(","):
            spark.sql(f"USE {database_name(args.sf, layout)}")
            for q in args.queries.split(","):
                df = spark.sql((QUERY_DIR / f"{q}.sql").read_text())
                df.collect()   # with AQE the final plan is only known after execution
                plan = df._jdf.queryExecution().executedPlan().toString()
                (plan_dir / f"sf{args.sf}_{layout}_{q}.txt").write_text(plan)
                c = count_ops(plan)
                w.writerow([datetime.now().isoformat(timespec="seconds"), args.sf, layout, q]
                           + [c[op] for op in OPERATORS] + [c["lineitemScans"]])
                print(f"sf{args.sf} {layout:<8} {q:<4} " +
                      " ".join(f"{k}={v}" for k, v in c.items() if v))
    spark.stop()


if __name__ == "__main__":
    main()
