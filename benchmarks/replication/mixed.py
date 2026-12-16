"""Measure replication across transactional column edits, compactions and retained readers."""
import argparse
from bisect import bisect_left, bisect_right
from pathlib import Path

from benchmark import collect, percentile, save
from sustained import measure

QUERIES = ("pinned_total", "pinned_search", "current_total", "current_hit", "current_miss")


def check_refresh(args, mode, batch):
    through = batch["through"]
    compact = through % args.every == 0
    if compact and mode == "previous":
        expected = ("full", -1)
    else:
        # The last request before compaction also changes the term on
        # entity 1. Count it once when this batch already updates its score.
        extra = compact and (through - 1) % args.rows >= args.batch
        expected = ("incremental", args.batch + int(extra))
    actual = (batch["refresh"], batch["changed_rows"])
    if actual != expected:
        raise ValueError(f"At write {through}, expected refresh {expected}, got {actual}")


def query_times(key, reads):
    # The residual includes snapshot acquisition, arithmetic, clock calls
    # and result checks. Do not charge any of that to the individual queries.
    columns = {name: [] for name in (*QUERIES, "other")}
    for start, end, _, *durations in reads:
        durations.append(end - start - sum(durations))
        if len(durations) != len(columns) or min(durations) < 0:
            raise ValueError("Missing or overlapping reader timings")
        for samples, duration in zip(columns.values(), durations):
            samples.append(duration)
    return [dict(**key, query=name, calls=len(samples), total_ns=sum(samples),
                 p50_ns=percentile(samples, 50), p99_ns=percentile(samples, 99))
            for name, samples in columns.items()]


def check_mixed(args, data, events):
    key, writes, batches, origin = data
    result, windows = measure(args, *data, args.rate)
    acks = [end for _, end in writes]
    reads, compactions = events["read"], events["compact"]
    if not reads or len(compactions) != args.writes // args.every:
        raise ValueError("Missing read or compaction samples")
    for batch in batches:
        check_refresh(args, key["mode"], batch)
    started = [b["start_ns"] for b in batches]
    published = [b["published_ns"] for b in batches]
    last, visible = 0, 0
    for start, end, count, *_ in reads:
        # A publication happens inside sync. A concurrent read can see
        # either side, but it cannot miss a sync that already returned.
        lower = bisect_left(published, start) * args.batch
        upper = bisect_right(started, end) * args.batch
        if (start < last or end < start or count % args.batch or
                not max(visible, lower) <= count <= upper):
            raise ValueError("Invalid observation of a published snapshot")
        last, visible = end, count
    boundaries = []
    for i, (through, start, end, pages) in enumerate(compactions, 1):
        if through != i * args.every or pages <= 0:
            raise ValueError("Invalid compaction boundary")
        batch = batches[through // args.batch - 1]
        if (not acks[through-1] <= start <= end <= batch["start_ns"] or
                (through < args.writes and writes[through][0] < end)):
            raise ValueError("Invalid compaction boundary")
        boundaries.append(dict(**key, through=through, pages=pages, refresh=batch["refresh"],
                               changed_rows=batch["changed_rows"], start_ns=start-origin,
                               compact_ns=end-start, sync_ns=batch["published_ns"]-batch["start_ns"],
                               lag_ns=batch["published_ns"]-acks[through-1]))
    normal = [b["published_ns"] - b["start_ns"] for b in batches if b["through"] % args.every]
    checks = [end - start for start, end, *_ in reads]
    result.update(compact_every=args.every, compactions=len(compactions),
                  full_refreshes=sum(b["refresh"] == "full" for b in batches),
                  observations=len(reads), snapshots_observed=len({s[2] for s in reads}),
                  read_p50_ns=percentile(checks, 50), read_p99_ns=percentile(checks, 99),
                  ordinary_sync_p50_ns=percentile(normal, 50),
                  compact_sync_p50_ns=percentile([b["sync_ns"] for b in boundaries], 50),
                  compact_p50_ns=percentile([b["compact_ns"] for b in boundaries], 50))
    return result, windows, boundaries, query_times(key, reads)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--previous", type=Path, help="M7 (7be9121f) built with the same mixed driver")
    parser.add_argument("--rows", type=int, default=2048)
    parser.add_argument("--rate", type=int, default=1024)
    parser.add_argument("--seconds", type=int, default=12)
    parser.add_argument("--batch", type=int, default=32)
    parser.add_argument("--every", type=int, default=1024, help="Compact after this many writes")
    parser.add_argument("--rounds", type=int, default=1)
    args = parser.parse_args()
    args.writes = args.rate * args.seconds
    if (args.seconds < 2 or args.rounds < 1 or args.rate < 1 or args.batch < 1
            or args.rows < max(64, args.batch)
            or args.every <= args.batch or args.every % args.batch or args.writes % args.every
            or args.writes < 4 * args.batch):
        parser.error("Use at least four batches and whole epochs of two or more batches")
    args.output.mkdir(parents=True)
    modes = ["previous", "mixed"] if args.previous else ["mixed"]
    results, windows, boundaries, queries = [], [], [], []
    for run in range(1, args.rounds + 1):
        for order, mode in enumerate(modes if run % 2 else reversed(modes), 1):
            events = {"read": [], "compact": []}
            data = collect(args, mode, run, order, args.rate, mixed=events)
            stats, points, edges, times = check_mixed(args, data, events)
            results.append(stats)
            windows.extend(points)
            boundaries.extend(edges)
            queries.extend(times)
            save(args.output / "trials.csv", results)
            save(args.output / "windows.csv", windows)
            save(args.output / "compactions.csv", boundaries)
            save(args.output / "queries.csv", queries)
            print(f"{run} {mode} full {stats['full_refreshes']}/{stats['syncs']}"
                  f" reads {stats['observations']} read p99 {stats['read_p99_ns']/1e6:.1f} ms"
                  f" lag p99 {stats['lag_p99_ns']/1e6:.1f} ms"
                  f" pending {stats['pending_at_stop']} backlog {stats['backlog_at_stop']}"
                  f" peak {stats['peak_backlog']}", flush=True)


if __name__ == "__main__":
    main()
