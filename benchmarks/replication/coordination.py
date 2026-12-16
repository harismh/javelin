"""Separate the writer, idle-source replay and live replication on one build."""
import argparse
from pathlib import Path

from benchmark import collect, percentile, save
from build_trace import PHASES
from sustained import SECOND, measure


def replay(args, key, writes, batches):
    if batches[0]["start_ns"] < writes[-1][1]:
        raise ValueError("Replay started before the primary was idle")
    elapsed = batches[-1]["published_ns"] - batches[0]["start_ns"]
    sync = [b["published_ns"] - b["start_ns"] for b in batches]
    return dict(**key, rows=args.rows, writes=len(writes), batch=args.batch,
                syncs=len(sync), replay_ns=elapsed, commits_per_s=round(len(writes) * SECOND / elapsed, 2),
                sync_p50_ns=percentile(sync, 50), sync_p99_ns=percentile(sync, 99))


def breakdown(key, event, samples, walls):
    """Account for every request, including work outside all instrumented scopes."""
    n = len(PHASES)
    if len(samples) != len(walls) or any(len(s) != 2 * n for s in samples):
        raise ValueError("Missing diagnostic samples")
    remaining = [wall - sum(s[:n]) for wall, s in zip(walls, samples)]
    if min(remaining) < 0:
        raise ValueError("Overlapping phase timings")
    for i, name in enumerate((*PHASES, "other")):
        times = remaining if i == n else [s[i] for s in samples]
        calls = None if i == n else sum(s[i+n] for s in samples)
        if name in ("flush", "publish", "commit", "lock") and not calls:
            raise ValueError(f"No {name} calls observed during {event}")
        yield dict(**key, event=event, operations=len(samples), phase=name, calls=calls,
                   wall_ns=sum(walls), total_ns=sum(times), p50_ns=percentile(times, 50),
                   p99_ns=percentile(times, 99), max_ns=max(times))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--previous", type=Path, help="Include live replication on the M5 cursor build")
    parser.add_argument("--datalevin", type=Path, help="Include the original strict WAL writer")
    parser.add_argument("--modes", nargs="+", choices=["writer", "replay", "follow"],
                        default=["writer", "replay", "follow"])
    parser.add_argument("--trace", action="store_true", help="Use a build_trace.py binary only")
    parser.add_argument("--rows", type=int, default=8192)
    parser.add_argument("--rate", type=int, default=1024)
    parser.add_argument("--seconds", type=int, default=60)
    parser.add_argument("--batch", type=int, default=32)
    parser.add_argument("--rounds", type=int, default=1)
    args = parser.parse_args()
    args.writes = args.rate * args.seconds
    if (args.seconds < 2 or args.rounds < 1 or args.rows < max(args.batch, 64) or args.batch < 1
            or args.writes < 4 * args.batch or args.writes % args.batch):
        parser.error("Use at least two seconds, four whole batches and at least one batch of rows")
    if args.trace and args.datalevin:
        parser.error("Use the uninstrumented run for Datalevin")
    args.output.mkdir(parents=True)
    arms = list(args.modes)
    if args.previous:
        arms.insert(0, "previous")
    if args.datalevin:
        arms.append("datalevin")
    trials, windows, idle, phases = [], [], [], []
    for i in range(args.rounds):
        offset = i % len(arms)
        for order, label in enumerate(arms[offset:] + arms[:offset], 1):
            profiles = dict(write=[], batch=[]) if args.trace else None
            rate = None if label == "replay" else args.rate
            data = collect(args, label, i + 1, order, rate, profiles)
            key, writes, batches, _ = data
            if profiles:
                phases.extend(breakdown(key, "write", profiles["write"], [b-a for a, b in writes]))
                if batches:
                    phases.extend(breakdown(key, "batch", profiles["batch"],
                                            [b["published_ns"] - b["start_ns"] for b in batches]))
                save(args.output / "phases.csv", phases)
            if label == "replay":
                result = replay(args, key, writes, batches)
                idle.append(result)
                save(args.output / "replay.csv", idle)
                print(f"{i+1} replay {result['commits_per_s']} commits/s", flush=True)
            else:
                result, points = measure(args, *data, rate)
                trials.append(result)
                windows.extend(points)
                save(args.output / "trials.csv", trials)
                save(args.output / "windows.csv", windows)
                print(f"{i+1} {label} pending {result['pending_at_stop']}"
                      f" write p99 {result['write_p99_ns']/1e6:.3f} ms"
                      + (f" backlog {result['backlog_at_stop']} peak {result['peak_backlog']}"
                         f" lag p99 {result['lag_p99_ns']/1e6:.1f} ms" if batches else ""), flush=True)


if __name__ == "__main__":
    main()
