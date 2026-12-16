"""Run fresh primary and replica processes and validate their publication boundaries."""
import argparse
from bisect import bisect_right
import csv
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent


def percentile(samples, pct):
    return sorted(samples)[(pct * len(samples) - 1) // 100]


def command(args, label, root):
    if label == "datalevin":
        return (["clojure", "-J-Xmx5g", "-M:dev", HERE / "datalevin.clj", HERE / "writes.cljc",
                 root / "primary", str(args.rows), str(args.writes)], args.datalevin)
    binary = args.base if label in ("full", "scan") else args.binary
    if label == "previous":
        binary = args.previous
    mode = label if label in ("writer", "trim", "replay") else "follow"
    return ([binary.resolve(), root, mode, str(args.rows), str(args.writes), str(args.batch)], HERE)


def collect(args, label, run, order, rate=None, profiles=None, mixed=None):
    with tempfile.TemporaryDirectory(prefix="javelin-follow-") as scratch:
        cmd, cwd = command(args, label, Path(scratch))
        if rate:
            cmd.append(str(rate))
        if mixed is not None:
            cmd.append(str(args.every))
        proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                              timeout=300 + (args.writes // rate if rate else 0))
        lines = list(csv.reader(proc.stdout.splitlines()))
        # AOT errors can be returned in stdout with a zero exit status.
        if proc.returncode or not lines or lines[-1] != ["verified", str(args.writes)]:
            raise RuntimeError(f"{label} trial failed\n{proc.stderr[-1600:]}\n{proc.stdout[-1600:]}")
    writes, batches = [], []
    origin = None
    following = label not in ("writer", "datalevin")
    key = dict(run=run, order=order, mode=label)
    for event, *values in lines[:-1]:
        if profiles is not None and event in ("write", "batch"):
            width = 2 if event == "write" else (11 if rate else 9)
            profiles[event].append(tuple(map(int, values[width:])))
            values = values[:width]
        if mixed is not None and event in ("compact", "read"):
            mixed[event].append(tuple(map(int, values)))
        elif event == "schedule":
            if origin is not None or rate != int(values[1]):
                raise ValueError("Unexpected write schedule")
            origin = int(values[0])
        elif event == "write":
            start, end = map(int, values)
            if start > end or (writes and start < writes[-1][1]):
                raise ValueError("Primary timestamps out of order")
            writes.append((start, end))
        elif event == "batch":
            through, start, end, size, before, after, trim = map(int, values[:7])
            refresh, changed = values[7:9]
            if (through != (len(batches) + 1) * args.batch or size <= 0 or end < start
                    or (batches and start < batches[-1]["published_ns"])):
                raise ValueError("Invalid sync boundary")
            # Mixed runs check the exact refresh and net row count after
            # matching the compaction commits to the writer's schedule.
            if mixed is None:
                if label == "full" and refresh != "full":
                    raise ValueError("Expected a full snapshot rebuild")
                if label != "full" and (refresh != "incremental" or int(changed) != args.batch):
                    raise ValueError(f"Unexpected refresh path {refresh}, {changed} rows")
            trimming = label == "trim" and through % (4 * args.batch) == 0
            if (trimming and not (0 < after < before and trim > 0)) or (
                    not trimming and (before != after or trim != 0)):
                raise ValueError("Unexpected WAL retention result")
            batches.append(dict(**key, through=through, start_ns=start, published_ns=end,
                                body_bytes=size, wal_before=before, wal_after=after,
                                trim_ns=trim, refresh=refresh, changed_rows=int(changed)))
            if rate:
                captured, scanned = map(int, values[9:])
                if not through <= captured <= args.writes:
                    raise ValueError("Capture outside measured history")
                batches[-1].update(captured=captured, scanned=scanned)
                if mixed is not None:
                    batches[-1].update(commits=args.batch + int(through % args.every == 0))
        else:
            raise ValueError(f"Unexpected benchmark event {event}")
    if len(writes) != args.writes or len(batches) != (args.writes // args.batch if following else 0):
        raise ValueError("Incomplete run")
    if rate and origin is None:
        raise ValueError("Missing write schedule")
    return key, writes, batches, origin


def summarize(args, key, writes, batches):
    elapsed = writes[-1][1] - writes[0][0]
    latency = [end - start for start, end in writes]
    result = dict(**key, rows=args.rows, writes=args.writes, batch=args.batch,
                  writer_ns=elapsed, write_p50_ns=percentile(latency, 50),
                  write_p99_ns=percentile(latency, 99), syncs=len(batches))
    if batches:
        lag = [batches[i // args.batch]["published_ns"] - end for i, (_, end) in enumerate(writes)]
        if min(lag) < 0 or any(b["start_ns"] < writes[b["through"] - 1][1] for b in batches):
            raise ValueError("Published before the last acknowledgement in a batch")
        published = [b["published_ns"] for b in batches]
        result.update(lag_p50_ns=percentile(lag, 50), lag_p99_ns=percentile(lag, 99),
                      sync_ns=sum(b["published_ns"] - b["start_ns"] for b in batches),
                      drain_ns=lag[-1], trim_ns=sum(b["trim_ns"] for b in batches),
                      overlap_writes=sum(batches[bisect_right(published, start)]["start_ns"] < end
                                         for start, end in writes),
                      peak_wal_bytes=max(b["wal_before"] for b in batches),
                      final_wal_bytes=batches[-1]["wal_after"])
    return result


def trial(args, label, run, order):
    key, writes, batches, _ = collect(args, label, run, order)
    return summarize(args, key, writes, batches), batches


def save(path, rows):
    if rows:
        fields = list(dict.fromkeys(k for row in rows for k in row))
        with path.open("w", newline="") as f:
            writer = csv.DictWriter(f, fields, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--base", type=Path, help="Optional pre-incremental replication-base binary")
    parser.add_argument("--datalevin", type=Path, help="Optional Datalevin checkout for the writer control")
    parser.add_argument("--rows", type=int, default=8192)
    parser.add_argument("--writes", type=int, default=512)
    parser.add_argument("--batch", type=int, default=32)
    parser.add_argument("--rounds", type=int, default=3)
    args = parser.parse_args()
    if (args.batch < 1 or args.rounds < 1 or args.rows < max(64, args.writes)
            or args.writes < 4 * args.batch or args.writes % args.batch):
        parser.error("Use at least 64 rows, at most one write per row and four or more whole batches")
    args.output.mkdir(parents=True)
    arms = ["writer", "incremental", "trim"]
    if args.base:
        arms.insert(1, "full")
    if args.datalevin:
        arms.append("datalevin")
    trials, batches = [], []
    for i in range(args.rounds):
        offset = i % len(arms)
        for order, label in enumerate(arms[offset:] + arms[:offset], 1):
            result, steps = trial(args, label, i + 1, order)
            trials.append(result)
            batches.extend(steps)
            save(args.output / "trials.csv", trials)
            save(args.output / "batches.csv", batches)
            print(f"{i+1} {label} writer p99 {result['write_p99_ns']/1e6:.3f} ms"
                  + (f", lag p99 {result['lag_p99_ns']/1e6:.1f} ms" if steps else ""), flush=True)


if __name__ == "__main__":
    main()
