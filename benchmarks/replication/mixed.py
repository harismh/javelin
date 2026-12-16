"""Measure replication across transactional column edits, compactions and retained readers."""
import argparse
from bisect import bisect_right
from pathlib import Path

from benchmark import collect, percentile, save
from sustained import measure


def check_mixed(args, data, events):
    key, writes, batches, origin = data
    result, windows = measure(args, *data, args.rate)
    acks = [end for _, end in writes]
    reads, compactions = events["read"], events["compact"]
    if not reads or len(compactions) != args.writes // args.every:
        raise ValueError("Missing read or compaction samples")
    last, visible = 0, 0
    for start, end, count in reads:
        if (start < last or end < start or count % args.batch or
                not visible <= count <= bisect_right(acks, end)):
            raise ValueError("Invalid observation of a published snapshot")
        last, visible = end, count
    boundaries = []
    for i, (through, start, end, pages) in enumerate(compactions, 1):
        if through != i * args.every or pages <= 0:
            raise ValueError("Invalid compaction boundary")
        batch = batches[through // args.batch - 1]
        if (batch["refresh"] != "full" or
                not acks[through-1] <= start <= end <= batch["start_ns"] or
                (through < args.writes and writes[through][0] < end)):
            raise ValueError("Invalid compaction boundary")
        boundaries.append(dict(**key, through=through, pages=pages, start_ns=start-origin,
                               compact_ns=end-start, sync_ns=batch["published_ns"]-batch["start_ns"],
                               lag_ns=batch["published_ns"]-acks[through-1]))
    normal = [b["published_ns"] - b["start_ns"] for b in batches if b["through"] % args.every]
    result.update(compact_every=args.every, compactions=len(compactions),
                  full_refreshes=sum(b["refresh"] == "full" for b in batches),
                  observations=len(reads), snapshots_observed=len({s[2] for s in reads}),
                  read_p99_ns=percentile([b-a for a, b, _ in reads], 99),
                  ordinary_sync_p50_ns=percentile(normal, 50),
                  compact_sync_p50_ns=percentile([b["sync_ns"] for b in boundaries], 50),
                  compact_p50_ns=percentile([b["compact_ns"] for b in boundaries], 50))
    return result, windows, boundaries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--previous", type=Path, help="M6 built with the same mixed driver")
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
    results, windows, boundaries = [], [], []
    for run in range(1, args.rounds + 1):
        for order, mode in enumerate(modes if run % 2 else reversed(modes), 1):
            events = {"read": [], "compact": []}
            data = collect(args, mode, run, order, args.rate, mixed=events)
            stats, points, edges = check_mixed(args, data, events)
            results.append(stats)
            windows.extend(points)
            boundaries.extend(edges)
            save(args.output / "trials.csv", results)
            save(args.output / "windows.csv", windows)
            save(args.output / "compactions.csv", boundaries)
            print(f"{run} {mode} full {stats['full_refreshes']}/{stats['syncs']}"
                  f" reads {stats['observations']} lag p99 {stats['lag_p99_ns']/1e6:.1f} ms"
                  f" pending {stats['pending_at_stop']} backlog {stats['backlog_at_stop']}"
                  f" peak {stats['peak_backlog']}", flush=True)


if __name__ == "__main__":
    main()
