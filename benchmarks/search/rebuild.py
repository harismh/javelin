#!/usr/bin/env python3
"""Compare graph replacement and competing write latency in matched stores."""

import argparse
import csv
from pathlib import Path
import statistics
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MODES = ("previous", "default", "deferred", "datalevin")
METRICS = ("update_ns", "build_ns", "publish_ns", "total_ns", "edit_wal_bytes",
           "total_wal_bytes", "probes", "completed_during", "slowest_probe_ns")


def parse(text, mode, rows, trial, schedules):
    lines = text.strip().splitlines()
    if not lines or lines[-1] != "REBUILD-OK":
        # Some jank exceptions are printed even when the child exits zero.
        raise ValueError(f"Missing successful close and reopen checks: {text[:800]}")
    results, probes, timings = [], [], []
    for line in lines[:-1]:
        kind, *fields = line.split(",")
        if kind == "probe":
            start, stop = map(int, fields)
            if start < 0 or start >= stop or (timings and start < timings[-1][1]):
                raise ValueError("Invalid closed-loop write interval")
            timings.append((start, stop))
            continue
        if kind != "verified" or len(results) >= len(schedules) or fields[0] != schedules[len(results)]:
            raise ValueError(f"Unexpected result or schedule: {line}")
        schedule = fields[0]
        batch, total, update, build, publish, edit_bytes, total_bytes, count = map(int, fields[1:])
        deferred = mode == "deferred"
        isolated = schedule == "isolated"
        if (batch != rows // 4 + 1 or update <= 0 or total != update + build + publish
                or (deferred and min(build, publish) <= 0)
                or (not deferred and (build != 0 or publish != 0))):
            raise ValueError(f"Invalid batch or maintenance times: {line}")
        if mode == "datalevin":
            if edit_bytes or total_bytes:
                raise ValueError("Unexpected native journal measurement")
        elif not (0 < edit_bytes <= total_bytes):
            raise ValueError("Missing journal growth")
        elif isolated and (total_bytes > edit_bytes) != deferred:
            raise ValueError("Unexpected graph publication frame")
        observed = [(a, b) for a, b in timings if a < total]
        if count != len(timings) or (isolated and count) or (not isolated and not observed):
            raise ValueError("Missing or misplaced competing write")
        keys = dict(mode=mode, rows=rows, batch=batch, trial=trial, schedule=schedule)
        for a, b in timings:
            probes.append(dict(**keys, start_ns=a, end_ns=b, latency_ns=b-a))
        # Only the isolated schedule can attribute the bytes to the graph work.
        include_wal = isolated and mode != "datalevin"
        results.append(dict(**keys, update_ns=update, build_ns=build or None,
                            publish_ns=publish or None, total_ns=total,
                            edit_wal_bytes=edit_bytes if include_wal else None,
                            total_wal_bytes=total_bytes if include_wal else None,
                            probes=len(observed) if observed else None,
                            completed_during=sum(b <= total for a, b in observed) if observed else None,
                            slowest_probe_ns=max((b-a for a, b in observed), default=None)))
        timings = []
    if timings or len(results) != len(schedules):
        raise ValueError("Incomplete measurements")
    return results, probes


def run(args, mode, trial):
    schedules = ("isolated", "contended") if trial % 2 else ("contended", "isolated")
    with tempfile.TemporaryDirectory(prefix="javelin-graph-") as tmp:
        params = [tmp, str(args.rows), schedules[0]]
        cwd = ROOT
        if mode == "datalevin":
            cmd = ["clojure", "-M:dev", HERE / "rebuild_datalevin.clj", *params]
            cwd = args.datalevin
        elif mode == "previous":
            cmd = [args.previous, *params]
        else:
            cmd = [args.binary, *params, mode]
        child = subprocess.run(cmd, cwd=cwd, timeout=600, capture_output=True,
                               text=True, errors="replace")
        if child.returncode:
            raise RuntimeError(f"{cmd} failed\n{child.stdout[:600]}\n{child.stderr[-1200:]}")
        return parse(child.stdout, mode, args.rows, trial, schedules)


def summarize(results):
    groups = {}
    for r in results:
        key = r["schedule"], r["mode"], r["rows"], r["batch"]
        groups.setdefault(key, []).append(r)
    for (schedule, mode, rows, batch), group in groups.items():
        summary = dict(schedule=schedule, mode=mode, rows=rows, batch=batch, trials=len(group))
        for name in METRICS:
            samples = [r[name] for r in group]
            summary[name] = None if samples[0] is None else statistics.median(samples)
        yield summary


def write_csv(path, data):
    with path.open("x", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=data[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(data)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--binary", type=Path, default=ROOT / "target/jank/vector-rebuild/rebuild-bench")
    cli.add_argument("--previous", type=Path, required=True, help="M9 rebuild-base binary")
    cli.add_argument("--datalevin", type=Path, required=True, help="Original Datalevin checkout")
    cli.add_argument("--rows", type=int, default=1024)
    cli.add_argument("--rounds", type=int, default=4)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    if not 256 <= args.rows <= 32000 or args.rounds < 1:
        cli.error("Expected 256–32000 vectors and at least one round")
    args.previous = args.previous.resolve()
    args.binary = args.binary.resolve()
    args.datalevin = args.datalevin.resolve()
    args.out.mkdir(parents=True, exist_ok=False)
    results, probes = [], []
    for i in range(args.rounds):
        offset = i % len(MODES)
        for mode in MODES[offset:] + MODES[:offset]:
            pair, trace = run(args, mode, i + 1)
            results.extend(pair)
            probes.extend(trace)
            for r in pair:
                print(r, flush=True)
    write_csv(args.out / "trials.csv", results)
    write_csv(args.out / "probes.csv", probes)
    write_csv(args.out / "summary.csv", list(summarize(results)))


if __name__ == "__main__":
    main()
