#!/usr/bin/env python3
"""Verify and summarize paced mixed local-store trials with concurrent compaction."""
import argparse
from bisect import bisect_left, bisect_right
from collections import defaultdict
import csv
import gzip
import json
from math import ceil
from pathlib import Path
import re
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
sys.path.insert(0, str(ROOT / "benchmarks/JOB-bench/results/M40/tools"))
from sample import run, validate_memory

READ_COLUMNS = ("current_point", "current_sum", "current_hit", "current_miss",
                "retained_point", "retained_sum", "retained_hit", "retained_miss")


def quantiles(ns):
    values = sorted(ns)
    return {"count":len(values), "p50_ms":values[ceil(len(values)*.5)-1]/1e6,
            "p99_ms":values[ceil(len(values)*.99)-1]/1e6, "max_ms":values[-1]/1e6}


def read_events(path):
    events = defaultdict(list)
    for line in path.read_text().splitlines():
        stage, *fields = line.split(",")
        if stage in ("plan","storage","capacity"):
            events[stage].append(line.split(",",2)[1:])
            continue
        assert stage in {"initial", "schedule", "read", "write", "compact", "verified", "retained-end", "reopened"}, line
        events[stage].append(tuple(map(int, fields)))
    return events


def interval_overlap(starts, ends, start, end):
    return bisect_left(starts, end) > bisect_right(ends, start)


def verify(prefix, sample_origin):
    events = read_events(prefix.with_suffix(".ednl"))
    initial, rows, n, rate, every = events["initial"][0]
    origin, offered_rate = events["schedule"][0]
    assert offered_rate == rate
    writes, compacts, reads = events["write"], events["compact"], events["read"]
    assert events["verified"] == events["reopened"] == [(n,)]
    retained_end, retained_revision = events["retained-end"][0]
    assert retained_revision == initial and len(writes) == n and len(compacts) == n//every and reads
    starts, ends = map(list, zip(*writes))
    deadlines = [origin + i * 10**9 // rate for i in range(n)]
    offered_end = origin + n * 10**9 // rate
    assert all(deadline <= start <= end for deadline, start, end in zip(deadlines, starts, ends))
    assert all(end <= next_start for end, next_start in zip(ends, starts[1:]))
    cstarts, cends = [], []
    for i, (through, start, end, revision, pages) in enumerate(compacts, 1):
        assert pages > 0 and through == i*every and revision == initial + through + i
        assert ends[through-1] <= start <= end
        if through < n:
            assert end <= starts[through]
        cstarts.append(start)
        cends.append(end)
    prior_end, last_rev = 0, initial
    observed_revisions = set()
    write_overlaps, compact_overlaps = 0, 0
    for start, end, revision, count, *clocks in reads:
        assert prior_end <= start <= end <= retained_end and last_rev <= revision
        assert len(clocks) == len(READ_COLUMNS) and min(clocks) >= 0 and sum(clocks) <= end - start
        assert bisect_right(ends, start) <= count <= bisect_right(starts, end)
        physical_compactions = revision - initial - count
        assert bisect_right(cends, start) <= physical_compactions <= bisect_right(cstarts, end)
        assert count == (revision - initial) - (revision - initial)//(every+1)
        write_overlaps += interval_overlap(starts, ends, start, end)
        compact_overlaps += interval_overlap(cstarts, cends, start, end)
        observed_revisions.add(revision)
        prior_end, last_rev = end, revision
    assert reads[-1][2:4] == (initial+n+len(compacts),n)
    memory = validate_memory(prefix)
    with gzip.open(prefix.with_suffix(".memory.csv.gz"), "rt") as stream:
        samples = [(sample_origin + round(float(row["elapsed_seconds"])*1e9),
                    int(row["physical_footprint_bytes"]), int(row["resident_bytes"]), int(row["disk_read_bytes"]))
                   for row in csv.DictReader(stream)]
    retained_samples = [sample for sample in samples if origin <= sample[0] <= retained_end]
    assert retained_samples
    capacities = dict(events["capacity"])
    assert set(capacities) == {"seed-unpinned", "retained-start", "retained-end", "released", "reopened"}
    capacity_numbers = {label: {key:int(value) for key,value in re.findall(r":([\w-]+) (\d+)(?=[, }])", report)}
                        for label,report in capacities.items()}
    for label in ("retained-start", "retained-end"):
        assert capacity_numbers[label]["active-column-readers"] >= 1
        assert capacity_numbers[label]["oldest-column-revision"] == initial
    for label in ("seed-unpinned", "released", "reopened"):
        assert capacity_numbers[label]["active-column-readers"] == capacity_numbers[label]["borrowed-readers"] == 0
    assert all(row["map-bytes"] >= row["high-water-bytes"] for row in capacity_numbers.values())
    read_ends = [row[1] for row in reads]
    windows = []
    for second in range(1, ceil((retained_end-origin)/1e9)+1):
        lower, upper = origin+(second-1)*10**9, origin+second*10**9
        offered = bisect_right(deadlines, upper)
        completed = bisect_right(ends, upper)
        memories = [s for s in retained_samples if lower < s[0] <= upper]
        windows.append({"second":second, "offered":offered, "acknowledged":completed,
                        "pending":offered-completed, "reads_complete":bisect_right(read_ends,upper),
                        "compactions_complete":bisect_right(cends,upper),
                        "footprint_peak_bytes":max((s[1] for s in memories),default=None),
                        "resident_peak_bytes":max((s[2] for s in memories),default=None)})
    summary = {"initial_revision":initial, "final_revision":reads[-1][2], "rows":rows,
               "offered_writes":n, "offered_rate":rate, "compactions":len(compacts),
               "observations":len(reads), "distinct_revisions":len(observed_revisions),
               "reads_overlapping_write":write_overlaps, "reads_overlapping_compaction":compact_overlaps,
               "ack_latency":quantiles([end-start for start,end in writes]),
               "offered_response":quantiles([end-deadline for end,deadline in zip(ends,deadlines)]),
               "reader_total":quantiles([row[1]-row[0] for row in reads]),
               "query_latencies":{name:quantiles([row[4+i] for row in reads]) for i,name in enumerate(READ_COLUMNS)},
               "compaction_latency":quantiles([end-start for start,end in zip(cstarts,cends)]),
               "peak_pending":max(i+1-bisect_right(ends,deadline) for i,deadline in enumerate(deadlines)),
               "pending_at_offer_end":n-bisect_right(ends,offered_end),
               "drain_seconds":max(0,max(ends[-1],cends[-1])-offered_end)/1e9,
               "peak_physical_footprint_bytes":memory["peak_physical_footprint_bytes"],
               "peak_resident_bytes":memory["peak_resident_bytes"],
               "retained_peak_footprint_bytes":max(row[1] for row in retained_samples),
               "retained_peak_resident_bytes":max(row[2] for row in retained_samples),
               "retained_final_footprint_bytes":retained_samples[-1][1],
               "retained_final_resident_bytes":retained_samples[-1][2],
               "retained_read_bytes":retained_samples[-1][3]-retained_samples[0][3],
               "plans":dict(events["plan"]),
               "storage_layouts":dict(events["storage"]),
               "map_capacity":capacity_numbers,
               "map_capacity_native":capacities,
               "all_points_and_answers_verified":True}
    return summary, windows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--scratch", type=Path, required=True)
    parser.add_argument("--arm", nargs=2, action="append", required=True, metavar=("ENGINE", "BINARY"))
    parser.add_argument("--rounds", type=int, default=1)
    parser.add_argument("--rows", type=int, default=16384)
    parser.add_argument("--rate", type=int, default=512)
    parser.add_argument("--seconds", type=int, default=60)
    parser.add_argument("--every", type=int, default=1024)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    args.scratch.mkdir(parents=True, exist_ok=True)
    n = args.rate*args.seconds
    assert n % args.every == 0 and args.every <= n
    results, windows = [], []
    for trial in range(args.rounds):
        for engine, binary in (args.arm if trial % 2 == 0 else reversed(args.arm)):
            label = f"{engine}-{trial}"
            prefix = args.output / label
            database = args.scratch / label
            database.mkdir()
            print(label,flush=True)
            sample_origin = time.clock_gettime_ns(time.CLOCK_MONOTONIC)
            run(prefix, [binary,database,args.rows,n,args.rate,args.every])
            result, points = verify(prefix,sample_origin)
            data_file = (database/"primary/data.mdb").stat()
            result["final_data_file_bytes"] = data_file.st_size
            result["final_data_allocated_bytes"] = data_file.st_blocks*512
            results.append({"engine":engine, "trial":trial, "sample_origin_ns":sample_origin, **result})
            windows.extend({"engine":engine,"trial":trial, **row} for row in points)
            (args.output / "summary.json").write_text(json.dumps(results,indent=2)+"\n")
            (args.output / "windows.json").write_text(json.dumps(windows,indent=2)+"\n")
            print(result,flush=True)
