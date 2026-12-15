"""Relate each physical commit to page volume and macOS whole-disk counters."""
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
import csv
from math import ceil
from pathlib import Path
from statistics import correlation
import sys

import write_trace
from write_trace import check, overlap

SLOW_NS = 10_000_000


def read(path):
    with path.open() as stream:
        return [{k: int(v) for k, v in row.items()} for row in csv.DictReader(stream)]


def save(path, rows, fields=None):
    with path.open("w") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields or list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def distribution(times):
    values = sorted(times)
    n = len(values)
    check(n > 0, "No syncs in sample")
    return dict(count=n, total_ns=sum(values), p50_ns=values[ceil(n / 2) - 1],
                p99_ns=values[ceil(n * .99) - 1], max_ns=values[-1],
                over_10ms=sum(t > SLOW_NS for t in values))


def controls(work, side):
    records = read(work / f"control-{side}.csv")
    check(len(records) == 3600, "Incomplete file control")
    order = Counter()
    last = 0
    for i, r in enumerate(records):
        cycle, pos = divmod(i, 3)
        check((r["cycle"], r["position"]) == (cycle, pos) and r["page_bytes"] == 16384,
              "Unexpected control schedule or page size")
        check(last <= r["write_start_ns"] <= r["sync_start_ns"] <= r["sync_end_ns"]
              and r["sync_end_ns"] - r["sync_start_ns"] == r["sync_ns"], "Invalid file timing")
        last = r["sync_end_ns"]
        order[pos, r["pages"]] += 1
    for pages in (1, 9, 16):
        check(all(order[pos, pages] == 400 for pos in range(3)), "Unbalanced control positions")
        yield dict(side=side, pages=pages,
                   **distribution(r["sync_ns"] for r in records if r["pages"] == pages))


def device_sampler(path):
    samples = read(path)
    stamps = [r["stamp_ns"] for r in samples]
    keys = ("write_bytes", "write_ops", "read_bytes", "read_ops")
    check(len(samples) > 1 and all(a["stamp_ns"] < b["stamp_ns"] and
          all(a[k] <= b[k] for k in keys) for a, b in zip(samples, samples[1:])),
          "Missing samples or disk counters went backwards")

    def enclosing(left, right):
        # Keep the actual, slightly longer sample span. Adjacent spans can overlap.
        i, j = bisect_right(stamps, left) - 1, bisect_left(stamps, right)
        check(0 <= i < j < len(samples), "Disk samples do not cover this window")
        gaps = [stamps[k + 1] - stamps[k] for k in range(i, j)]
        return dict(disk_span_ns=stamps[j] - stamps[i], max_gap_ns=max(gaps),
                    gaps_over_150ms=sum(t > 150_000_000 for t in gaps),
                    **{"disk_" + k: samples[j][k] - samples[i][k] for k in keys})
    return enclosing


def analyze(work):
    out = work / "trials"
    device = device_sampler(work / "disk.csv")
    summaries, volumes, windows, slow = [], [], [], []

    def inspect(trial, mix, batches, bounds):
        case = dict(trial=trial, workload=mix)
        trace = out / f"{trial}-trace-datalog-{mix.lower()}"
        ticks = [r["elapsed_ms"] for r in read(trace / f"javelin-datalog-{mix.lower()}-memory.csv")]
        sampling = device(bounds[0], bounds[-1])
        grouped = defaultdict(list)
        pages, times, intervals = [], [], []
        totals = Counter()
        for r in batches:
            start, elapsed = r["data_fsync_start_ns"], r["data_fsync_ns"]
            check(r["data_fsync_calls"] == 1 and r["sync0"] <= start <= start + elapsed <= r["meta0"],
                  "Expected one data-file fsync inside DLMDB sync")
            for kind in ("data_write_", "spill_write_"):
                check(r[kind + "bytes"] == 16384 * r[kind + "pages"] and
                      r[kind + "calls"] >= r[kind + "runs"], "Inconsistent DLMDB writes")
            check(r["data_write_pages"] >= r["data_write_runs"] > 0 and all(
                r["spill_write_" + k] <= r["data_write_" + k] for k in ("bytes", "pages", "calls", "runs")),
                "Missing pages or invalid spill counters")
            intervals.append((start, start + elapsed))
            # Include journal I/O and metadata for comparison. The native
            # page count is for the batch, not the size of a journal append.
            for phase in ("append", "wal", "pages", "fsync", "metadata"):
                if phase == "fsync":
                    a, b = start, start + elapsed
                else:
                    first, last = write_trace.INTERVALS[phase]
                    a, b = r[first], r[last]
                if bounds[0] <= a < bounds[-1] and b - a > SLOW_NS:
                    slow.append(dict(**case, batch=r["batch"], window=bisect_right(bounds, a),
                                     phase=phase, start_ns=a - r["origin"], elapsed_ns=b - a,
                                     batch_pages=r["data_write_pages"], **device(a, b)))
            if bounds[0] <= start < bounds[-1]:
                pages.append(r["data_write_pages"])
                times.append(elapsed)
                grouped[pages[-1]].append(elapsed)
                totals.update({k: v for k, v in r.items() if k.startswith(("data_write_", "spill_", "skipped_"))})
        summaries.append(dict(**case, **distribution(times), **totals,
                              pages_at_max=pages[times.index(max(times))],
                              spearman=round(correlation(pages, times, method="ranked"), 4),
                              disk_gaps_over_150ms=sampling["gaps_over_150ms"],
                              max_footprint_gap_ms=max(b - a for a, b in zip(ticks, ticks[1:]))))
        for p, latencies in sorted(grouped.items()):
            volumes.append(dict(**case, pages=p, **distribution(latencies)))
        for step, (left, right) in enumerate(zip(bounds, bounds[1:]), 1):
            duration = sum(overlap(a, b, left, right) for a, b in intervals)
            windows.append(dict(**case, window=step, wall_ns=right - left,
                                fsync_ns=duration, **device(left, right)))

    write_trace.main(out, inspect)
    check(sorted((r["trial"], r["workload"]) for r in summaries) ==
          [("1", "A"), ("1", "B"), ("2", "A"), ("2", "B")], "Expected two traces of each workload")
    with (out / "phase-windows.csv").open() as stream:
        for r, phase in zip(windows, csv.DictReader(stream), strict=True):
            check(all(str(r[k]) == phase[k] for k in ("trial", "workload", "window", "wall_ns"))
                  and r["fsync_ns"] <= int(phase["data_sync_ns"]), "Inconsistent phase windows")
    save(out / "sync.csv", summaries)
    save(out / "sync-pages.csv", volumes)
    save(out / "sync-windows.csv", windows)
    save(out / "slow-io.csv", slow,
         ["trial", "workload", "batch", "window", "phase", "start_ns", "elapsed_ns",
          "batch_pages", "disk_span_ns", "max_gap_ns", "gaps_over_150ms",
          "disk_write_bytes", "disk_write_ops", "disk_read_bytes", "disk_read_ops"])
    save(out / "control.csv", [*controls(work, "before"), *controls(work, "after")])


if __name__ == "__main__":
    analyze(Path(sys.argv[1]))
