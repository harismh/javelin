#!/usr/bin/env python3
"""Run the private DLMDB writer with a low-rate same-volume fsync sentinel."""
import argparse
import csv
from bisect import bisect_right
import os
from pathlib import Path
import subprocess

from summarize import quantile, summarize, write_csv

ROOT = Path(__file__).resolve().parents[3]
SENTINEL_SOURCE = ROOT / "benchmarks/ycsb/contention/sync-sentinel.c"


def run(binary, work):
    binary, work = binary.resolve(), work.resolve()
    if not binary.is_file():
        raise FileNotFoundError(binary)
    work.mkdir(parents=True, exist_ok=False)
    root = work / "database"
    root.mkdir()
    if root.stat().st_dev != work.stat().st_dev:
        raise ValueError("Database and sentinel output must be on the same volume")
    sentinel_binary = work / "sync-sentinel"
    subprocess.run(["cc", "-std=c11", "-O2", SENTINEL_SOURCE, "-o", sentinel_binary], check=True)
    env = dict(os.environ, JAVELIN_NATIVE_COMMIT_TRACE=str(work / "native.csv"))
    with (work / "sentinel.csv").open("x") as sentinel_out:
        sentinel = subprocess.Popen([sentinel_binary, work / "sentinel.tmp"],
                                    stdin=subprocess.PIPE, stdout=sentinel_out,
                                    stderr=subprocess.PIPE, text=True)
        try:
            ready = sentinel.stderr.readline()
            if ready != "ready\n":
                raise RuntimeError(f"Sentinel did not start: {ready!r}")
            with (work / "events.csv").open("x") as events, (work / "writer.stderr").open("x") as err:
                result = subprocess.run([binary, root, "writer", "8192", "61440", "32", "1024"],
                                        cwd=ROOT, env=env, stdout=events, stderr=err, timeout=180)
            if result.returncode:
                raise RuntimeError(f"Writer exited {result.returncode}; inspect writer.stderr")
        finally:
            if sentinel.stdin and not sentinel.stdin.closed:
                sentinel.stdin.close()
            sentinel_status = sentinel.wait(timeout=20)
        if sentinel_status:
            raise RuntimeError(f"Sentinel exited {sentinel_status}")

    analyze(work / "native.csv", work / "events.csv", work / "sentinel.csv", work)


def overlap_pairs(primary, sentinel):
    # The trace timestamps the whole commit. Bound the sync between the end
    # of the preceding flush and the start of the following metadata write.
    # Only count the interval covered by *every* possible sync placement.
    ends = [r["sync_end_ns"] for r in sentinel]
    for row in primary:
        start = row["start_ns"]
        earliest_end = start + row["flush_wall_ns"] + row["fsync_wall_ns"]
        latest_end = start + row["total_wall_ns"] - row["meta_wall_ns"]
        latest_start = latest_end - row["fsync_wall_ns"]
        i = bisect_right(ends, latest_start)
        while i < len(sentinel) and sentinel[i]["write_end_ns"] < earliest_end:
            probe = sentinel[i]
            overlap = min(earliest_end, ends[i]) - max(latest_start, probe["write_end_ns"])
            if overlap > 0:
                yield overlap, row, probe, earliest_end, latest_end
            i += 1


def analyze(native_path, events_path, sentinel_path, output):
    primary, origin, rate = summarize(native_path, events_path, output / "native-summary")
    if len(primary) != 61440 or rate != 1024:
        raise ValueError("Expected 61,440 synchronous commits scheduled at 1,024/s")
    with sentinel_path.open() as f:
        sentinel = [{k: int(v) for k, v in row.items()} for row in csv.DictReader(f)]
    if not sentinel or any(r["sample"] != i or r["sync_ns"] != r["sync_end_ns"] - r["write_end_ns"]
                           or r["sync_ns"] < 0 or (i and sentinel[i-1]["sync_end_ns"] > r["write_end_ns"])
                           for i, r in enumerate(sentinel)):
        raise ValueError("Incomplete or unordered sentinel intervals")
    overlap, slow, probe, lo, hi = max(overlap_pairs(primary, sentinel),
                                        default=(0, None, None, 0, 0), key=lambda pair: pair[0])
    native_sync = [r["fsync_wall_ns"] for r in primary]
    sentinel_sync = [r["sync_ns"] for r in sentinel]
    summary = [
        {"metric": "commits_verified", "value": len(primary), "unit": "count"},
        {"metric": "native_fsync_p50", "value": quantile(native_sync, .5), "unit": "ns"},
        {"metric": "native_fsync_p99", "value": quantile(native_sync, .99), "unit": "ns"},
        {"metric": "native_fsync_p999", "value": quantile(native_sync, .999), "unit": "ns"},
        {"metric": "native_fsync_over_10ms", "value": sum(x > 10_000_000 for x in native_sync), "unit": "count"},
        {"metric": "native_fsync_max", "value": max(native_sync), "unit": "ns"},
        {"metric": "sentinel_samples", "value": len(sentinel), "unit": "count"},
        {"metric": "sentinel_fsync_p50", "value": quantile(sentinel_sync, .5), "unit": "ns"},
        {"metric": "sentinel_fsync_p99", "value": quantile(sentinel_sync, .99), "unit": "ns"},
        {"metric": "sentinel_fsync_max", "value": max(sentinel_sync), "unit": "ns"},
        {"metric": "max_guaranteed_overlap", "value": overlap, "unit": "ns"},
    ]
    write_csv(output / "summary.csv", summary)
    if slow is not None:
        write_csv(output / "overlap.csv", [dict(
            native_txnid=slow["txnid"], sentinel_sample=probe["sample"],
            commit_start_ns=slow["start_ns"] - origin, commit_ns=slow["total_wall_ns"],
            flush_ns=slow["flush_wall_ns"], meta_ns=slow["meta_wall_ns"],
            native_fsync_ns=slow["fsync_wall_ns"], native_fsync_cpu_ns=slow["fsync_cpu_ns"],
            native_fsync_end_min_ns=lo - origin, native_fsync_end_max_ns=hi - origin,
            sentinel_sync_start_ns=probe["write_end_ns"] - origin,
            sentinel_sync_end_ns=probe["sync_end_ns"] - origin,
            sentinel_fsync_ns=probe["sync_ns"], sentinel_fsync_cpu_ns=probe["sync_cpu_ns"],
            guaranteed_overlap_ns=overlap)])
    print(f"Verified 61,440 commits, summary at {output / 'summary.csv'}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("work", type=Path)
    args = parser.parse_args()
    run(args.binary, args.work)
