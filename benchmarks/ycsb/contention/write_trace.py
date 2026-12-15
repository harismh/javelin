#!/usr/bin/env python3
"""Validate write traces and correlate slow requests with batch timings."""
import csv
from collections import Counter
from math import ceil
from pathlib import Path
from statistics import median
import sys

# These intervals are nested inside commit.
NATIVE = {"pages": ("pages0", "sync0"), "data_sync": ("sync0", "meta0"), "metadata": ("meta0", "meta1")}
MAIN = ("apply", "encode", "append", "wal", "commit", "publish")
INTERVALS = {stage: (stage + "0", stage + "1") for stage in MAIN} | NATIVE
APPLICATION = ("setup_ns", "change_ns", "snapshot_ns", "index_ns", "row_ns", "header_ns")


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def request_times(r):
    stamps = [r["enter"], r["lead"]]
    stamps.extend(ts for name, ts in r.items() if name.endswith(("0", "1")) and ts)
    stamps.append(r["exit"])
    check(stamps[0] > 0 and stamps == sorted(stamps), "Out-of-order trace")
    check(r["apply0"] and r["commit0"], "Missing transaction")
    for start, end in INTERVALS.values():
        check(bool(r[start]) == bool(r[end]), f"Incomplete phase {start}")
    check(bool(r["encode0"]) == bool(r["append0"]) == bool(r["wal0"]), "Partial journal write")
    times = {k: r[b] - r[a] for k, (a, b) in INTERVALS.items()}
    times.update(total=r["exit"] - r["enter"], queue=r["lead"] - r["enter"])
    times["other"] = times["total"] - times["queue"] - sum(times[s] for s in MAIN)
    check(times["other"] >= 0, "Overlapping phases")
    return times


def overlap(start, end, left, right):
    return max(0, min(end, right) - max(start, left))


def window_bounds(lanes, origin):
    return [origin + max(int(r[6]) for r in lanes if int(r[3]) == step)
            for step in range(4)]


def window_phases(lanes, batches, waits, bounds):
    """Clip each interval to the same latest-worker boundaries used by steady.py."""
    leaders = list(batches.values())
    origin = leaders[0]["origin"]
    width = len({r[2] for r in lanes})
    check(all(origin == r["origin"] and origin <= r["enter"] <= r["exit"] <= bounds[-1]
              for r in leaders), "Trace outside the measured process")
    for i, (left, right) in enumerate(zip(bounds, bounds[1:]), 1):
        span = right - left
        check(span > 0, "Invalid window")
        # Followers share their leader's stamps. Include each physical
        # transaction once, even if its sync straddles a deadline.
        costs = {name: sum(overlap(r[a], r[b], left, right) for r in leaders)
                 for name, (a, b) in INTERVALS.items()}
        check(sum(costs[name] for name in MAIN) <= span, "Overlapping batches")
        check(sum(costs[name] for name in NATIVE) <= costs["commit"], "Invalid commit phases")
        # Queue waits can overlap one another and the leader's work.
        queued = sum(overlap(a, b, left, right) for a, b in waits)
        check(0 <= queued <= width * span, "Excess queue time")
        yield dict(workers=width, window=i, wall_ns=span, queue_worker_ns=queued,
                   **{name + "_ns": t for name, t in costs.items()})


def application_costs(batches, sizes, bounds):
    """Keep only complete batches, since repeated per-write costs cannot be split at a deadline."""
    totals = Counter()
    per_write = {key: [] for key in (*APPLICATION, "apply_ns")}
    for key, r in batches.items():
        elapsed = r["apply1"] - r["apply0"]
        remainder = elapsed - sum(r[name] for name in APPLICATION)
        check(remainder >= 0 and r["writes"] == sizes[key], "Inconsistent application counters")
        if r["apply0"] >= bounds[0] and r["apply1"] <= bounds[-1]:
            totals.update(batches=1, writes=sizes[key], apply_ns=elapsed, other_ns=remainder)
            totals.update({name: r[name] for name in APPLICATION})
            for name in APPLICATION:
                per_write[name].append(r[name] / sizes[key])
            per_write["apply_ns"].append(elapsed / sizes[key])
    check(totals["batches"] > 0, "No measured applications")
    # One observation per physical batch. These are amortized stage
    # costs, distinct from the request latency percentiles in summary.csv.
    for name, values in per_write.items():
        totals["median_per_write_" + name] = round(median(values), 3)
    return totals


def page_costs(batches, sizes, bounds):
    """Compare physical I/O per update, even if the group size changes."""
    pages, apply, sync = [], [], []
    writes = 0
    for key, r in batches.items():
        check(r["data_write_pages"] > 0 and r["data_write_bytes"] == 16384 * r["data_write_pages"],
              "Expected whole 16 KiB DLMDB pages")
        start, elapsed = r["data_fsync_start_ns"], r["data_fsync_ns"]
        check(r["data_fsync_calls"] == 1 and r["sync0"] <= start <= start + elapsed <= r["meta0"],
              "Expected one data sync per physical group")
        if r["lead"] >= bounds[0] and r["commit1"] <= bounds[-1]:
            writes += sizes[key]
            pages.append(r["data_write_pages"])
            apply.append((r["apply1"] - r["apply0"]) / sizes[key])
            sync.append(elapsed / sizes[key])
    check(writes > 0, "No complete measured batches")
    pages.sort()
    return dict(groups=len(pages), writes=writes, data_pages=sum(pages),
                writes_per_group=round(writes / len(pages), 4),
                pages_per_write=round(sum(pages) / writes, 4),
                p99_group_pages=pages[ceil(len(pages) * .99) - 1], max_group_pages=pages[-1],
                median_apply_ns_per_write=round(median(apply), 3),
                median_fsync_ns_per_write=round(median(sync), 3))


def inspect(work, api, mix, trial, outliers, windows, applications, pages, on_sync=None):
    with (work / f"javelin-{api}-{mix}.csv").open() as stream:
        lanes = [r for r in csv.reader(stream) if r[0] == "lane"]
    requests = sum(int(r[5]) for r in lanes if r[3] == "3")
    sizes = Counter()
    batches = {}
    writes = []
    waits = []
    with (work / "write-trace.csv").open() as stream:
        for i, row in enumerate(csv.DictReader(stream), 1):
            r = {k: int(v) for k, v in row.items()}
            check(i == r["request"], "Non-contiguous request IDs")
            batch = r["batch"]
            times = request_times(r)
            if batch == i:
                batches[batch] = r
            elif "data_write_pages" in r:
                check(not any(v for k, v in r.items() if k.startswith(("data_", "spill_", "skipped_", "journal_"))),
                      "Follower counted physical I/O")
            sizes[batch] += 1
            writes.append((batch, times))
            waits.append((r["enter"], r["lead"]))
    check(len(writes) == requests > 0, f"Trace count differs from worker writes in {work}")
    check(set(sizes) == set(batches) and max(sizes.values()) <= 8, "Missing leader or oversized batch")

    # Only one batch can be committing per handle. While this request
    # waited, how much of its delay coincided with the preceding commit?
    previous = {}
    prior = None
    for batch, r in sorted(batches.items(), key=lambda item: item[1]["lead"]):
        if prior is not None:
            check(prior["commit1"] <= r["lead"], "Overlapping commits")
            previous[batch] = prior
        prior = r
    bounds = window_bounds(lanes, prior["origin"]) if "origin" in prior else None
    if bounds:
        windows.extend(dict(trial=trial, api=api, workload=mix.upper(), **r)
                       for r in window_phases(lanes, batches, waits, bounds))
        if "setup_ns" in prior:
            applications.append(dict(trial=trial, api=api, workload=mix.upper(),
                                     **application_costs(batches, sizes, bounds)))
        if "data_write_pages" in prior:
            pages.append(dict(trial=trial, api=api, workload=mix.upper(),
                              **page_costs(batches, sizes, bounds)))
        if on_sync:
            on_sync(trial, mix.upper(), batches.values(), bounds)
    for batch, times in writes:
        times["size"] = sizes[batch]
        p = previous.get(batch)
        start = batches[batch]["lead"] - times["queue"]
        for phase in ("commit", "wal", "apply", "append", "data_sync"):
            a, b = INTERVALS[phase]
            times["previous_" + phase] = overlap(p[a], p[b], start, batches[batch]["lead"]) if p else 0
    # Preserve the actual request and predecessor IDs. Independent maxima
    # across phases need not have occurred on the same request.
    for phase in ("total", "queue", "append", "wal", "data_sync"):
        i, (batch, times) = max(enumerate(writes, 1), key=lambda item: item[1][1][phase])
        # Zero denotes warmup. Older traces have no common time origin.
        window = sum(t < batches[batch]["lead"] for t in bounds) if bounds else None
        outliers.append(dict(trial=trial, api=api, workload=mix.upper(), slowest_by=phase,
                             leader_window=window,
                             request=i, batch=batch, previous_batch=previous.get(batch, {}).get("batch"),
                             size=sizes[batch],
                             **{k + "_us": v / 1000 for k, v in times.items() if k != "size"}))
    slow = sorted(writes, key=lambda x: x[1]["total"], reverse=True)[:ceil(requests / 100)]
    for kind, records in [("batch", [dict(request_times(r), size=sizes[i]) for i, r in batches.items()]),
                          ("write", [t for _, t in writes]), ("slowest_1pct", [t for _, t in slow])]:
        for phase in records[0]:
            if kind == "batch" and phase in ("queue", "total", "other"):
                continue
            values = sorted(t[phase] for t in records)
            n = len(values)
            scale = 1 if phase == "size" else 1000
            yield [kind, phase, n, "requests" if phase == "size" else "us",
                   round(sum(values) / n / scale, 3),
                   *(round(values[ceil(n * q / 100) - 1] / scale, 3) for q in (50, 99, 100))]


def main(out, on_sync=None):
    rows, outliers, windows, applications, pages = [], [], [], [], []
    with (out / "summary.csv").open() as stream:
        for row in csv.DictReader(stream):
            if row["build"] != "trace":
                continue
            trial, api, mix = row["trial"], row["api"], row["workload"]
            path = out / f"{trial}-trace-{api}-{mix.lower()}"
            for result in inspect(path, api, mix.lower(), trial, outliers, windows, applications, pages, on_sync):
                rows.append([trial, api, mix, *result])
    check(rows, "Missing write traces")
    with (out / "phases.csv").open("w") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["trial", "api", "workload", "population", "phase", "count", "unit",
                         "mean", "p50", "p99", "max"])
        writer.writerows(rows)
    with (out / "outliers.csv").open("w") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(outliers[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(outliers)
    for name, records in [("phase-windows", windows), ("application", applications), ("pages", pages)]:
        if not records:
            continue
        with (out / f"{name}.csv").open("w") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(records[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(records)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
