"""Attribute synchronous native commit timings to verified benchmark requests."""
import argparse
from bisect import bisect_right
import csv
import math
from itertools import chain
from pathlib import Path

STAGES = ("flush", "sync", "meta", "fsync", "meta_pwrite", "residual", "total")
OUTER_STAGES = STAGES[:3]
# MDB_NOSYNC, MDB_NOMETASYNC, MDB_WRITEMAP, MDB_MAPASYNC, MDB_INMEMORY.
NON_SYNC_MODES = 0x10000 | 0x40000 | 0x80000 | 0x100000 | 0x4000000


def quantile(values, fraction):
    values = sorted(values)
    return values[math.ceil(fraction * len(values)) - 1]


def events(path):
    write, batch, schedule, verified = [], [], None, None
    with path.open() as f:
        for kind, *parts in csv.reader(f):
            if kind == "write":
                write.append(tuple(map(int, parts)))
            elif kind == "batch":
                batch.append(tuple(map(int, parts[1:3])))
            elif kind == "schedule":
                if schedule is not None:
                    raise ValueError("Duplicate schedule")
                schedule = tuple(map(int, parts))
            elif kind == "verified":
                if verified is not None:
                    raise ValueError("Duplicate verification")
                verified = int(parts[0])
            else:
                raise ValueError(f"Unexpected event {kind!r}")
    if verified is None or verified != len(write) or not write or not schedule:
        raise ValueError("No complete verified benchmark schedule")
    origin, rate = schedule
    if rate <= 0 or any(a < origin + i * 1_000_000_000 // rate
                        for i, (a, _) in enumerate(write)):
        raise ValueError("Invalid or early write schedule")
    return write, batch, schedule


def collect(samples, intervals):
    starts = [start for start, _ in intervals]
    if any(end < begin or (i and intervals[i - 1][1] > begin)
           for i, (begin, end) in enumerate(intervals)):
        raise ValueError("Overlapping or reversed request windows")
    matched = []
    for row in samples:
        start = row["start_ns"]
        i = bisect_right(starts, start) - 1
        if i >= 0 and start + row["total_wall_ns"] <= intervals[i][1]:
            matched.append((i, row))
    return matched


def verify(samples):
    for row in samples:
        if row["rc"] != 0:
            raise ValueError(f"Failed measured native commit: {row}")
        if row["flags"] & NON_SYNC_MODES:
            raise ValueError(f"Expected the ordinary synchronous non-WRITEMAP mode: {row}")
        for stage in STAGES[:5]:
            if row[f"{stage}_calls"] != 1:
                raise ValueError(f"Expected one Darwin synchronous {stage}: {row}")
        for clock in ("wall", "cpu"):
            ns = lambda stage: row[f"{stage}_{clock}_ns"]
            if not (0 <= ns("fsync") <= ns("sync") and 0 <= ns("meta_pwrite") <= ns("meta")):
                raise ValueError(f"Inconsistent syscall/stage timings: {row}")
            row[f"residual_{clock}_ns"] = ns("total") - sum(ns(stage) for stage in OUTER_STAGES)
            if ns("residual") < 0:
                raise ValueError(f"Native stages overlap: {row}")


def aggregate(scope, matched):
    rows = [row for _, row in matched]
    total = sum(row["total_wall_ns"] for row in rows)
    for stage in STAGES:
        out = {"scope": scope, "stage": stage, "commits": len(rows),
               "calls": sum(row.get(f"{stage}_calls", 1) for row in rows)}
        for clock in ("wall", "cpu"):
            values = [row[f"{stage}_{clock}_ns"] for row in rows]
            out[f"{clock}_sum_ns"] = sum(values)
            out[f"{clock}_mean_ns"] = round(sum(values) / len(values), 2)
            for label, fraction in (("p50", .5), ("p95", .95), ("p99", .99), ("p999", .999)):
                out[f"{clock}_{label}_ns"] = quantile(values, fraction)
            out[f"{clock}_max_ns"] = max(values)
        out["pct_native_wall"] = round(out["wall_sum_ns"] * 100 / total, 3)
        yield out


def write_csv(path, rows):
    rows = list(rows)
    with path.open("x", newline="") as f:
        out = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        out.writeheader()
        out.writerows(rows)


def summarize(native_path, events_path, output):
    with native_path.open() as f:
        samples = [{k: int(v) for k, v in row.items()} for row in csv.DictReader(f)]
    writes, batches, (origin, rate) = events(events_path)
    by_thread = {}
    for entry in collect(samples, writes):
        by_thread.setdefault(entry[1]["thread"], []).append(entry)
    [primary] = [entries for entries in by_thread.values()
                 if len(entries) == len(writes) and {i for i, _ in entries} == set(range(len(writes)))]
    primary_thread = primary[0][1]["thread"]
    replica = collect((row for row in samples if row["thread"] != primary_thread), batches)
    if batches and {i for i, _ in replica} != set(range(len(batches))):
        raise ValueError("One or more replica batches lack an observed native commit")
    verify(row for _, row in chain(primary, replica))
    output.mkdir(parents=True)
    grouped = [("primary", primary, writes)]
    if replica:
        grouped.append(("replica", replica, batches))
    write_csv(output / "stages.csv", (stage for scope, match, _ in grouped
                                      for stage in aggregate(scope, match)))
    stages = (*OUTER_STAGES, "residual")
    write_csv(output / "worst.csv",
              (dict(scope=scope, request=i + 1, since_begin_ns=row["start_ns"] - origin,
                    request_wall_ns=intervals[i][1] - intervals[i][0],
                    dominant=max(stages, key=lambda stage: row[f"{stage}_wall_ns"]), **row)
               for scope, match, intervals in grouped
               for i, row in sorted(match, key=lambda item: item[1]["total_wall_ns"], reverse=True)[:10]))
    native_ns = sum(row["total_wall_ns"] for _, row in primary)
    write_ns = [end - start for start, end in writes]
    response = [end - origin - i * 1000000000 // rate for i, (_, end) in enumerate(writes)]
    write_csv(output / "writer.csv",
              [dict(requests=len(writes), rate=rate, native_ns=native_ns, service_ns=sum(write_ns),
                    service_p99_ns=quantile(write_ns, .99), response_p99_ns=quantile(response, .99))])
    print(f"{len(primary)} primary native commits, {len(replica)} replica native commits, "
          f"{native_ns/sum(write_ns):.1%} of writer service in native commit")
    print(f"Write service p99 {quantile(write_ns, .99)/1e6:.3f} ms, "
          f"scheduled response p99 {quantile(response, .99)/1e6:.3f} ms")
    return [row for _, row in primary], origin, rate


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("native", type=Path)
    parser.add_argument("events", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    summarize(args.native, args.events, args.output)
