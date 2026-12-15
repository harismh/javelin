#!/usr/bin/env python3
"""Trace one Datalog A/B pair alongside an independent sync on the same volume."""
import argparse
from bisect import bisect_right
from pathlib import Path
import subprocess
import sys

import write_trace
from sync_costs import SLOW_NS, distribution, read, save
from write_trace import check, overlap

HERE = Path(__file__).resolve().parent


def run(work, verify):
    matrix = [sys.executable, "-B", HERE / "matrix.py", work, "trials", "pages",
              "trace", "--runs", "1"]
    if verify:
        subprocess.run([*matrix, "--verify"], check=True)
        return

    # All timestamps are CLOCK_MONOTONIC on this host. The separate process
    # must span the entire replay, with no samples from earlier sessions.
    if (work / "trials").exists():
        raise FileExistsError("Use a fresh work directory or --verify")
    with (work / "sentinel.csv").open("x") as log, subprocess.Popen(
            [work / "sync-sentinel", work / "sentinel.tmp"], stdin=subprocess.PIPE,
            stdout=log, stderr=subprocess.PIPE, text=True) as sentinel:
        try:
            ready = sentinel.stderr.readline()
            check(ready == "ready\n", f"Could not start sentinel: {ready}")
            subprocess.run(matrix, check=True)
            check(sentinel.poll() is None, "Sentinel exited during replay")
        finally:
            sentinel.stdin.close()
            if sentinel.wait():
                raise RuntimeError(sentinel.stderr.read() or "Sentinel failed")


def validate_probe(samples):
    previous = None
    for i, s in enumerate(samples):
        start, written, end = s["write_start_ns"], s["write_end_ns"], s["sync_end_ns"]
        check(i == s["sample"] and s["page_bytes"] == 16384, "Unexpected control page")
        check(0 < s["scheduled_ns"] <= start <= written <= end and
              s["late_ns"] == start - s["scheduled_ns"] and
              s["write_ns"] == written - start and s["sync_ns"] == end - written,
              "Inconsistent control times")
        if previous:
            check(previous["sync_end_ns"] <= s["scheduled_ns"] and
                  s["start_gap_ns"] == start - previous["write_start_ns"], "Invalid control gap")
        previous = s
    check(previous is not None, "Missing control")


def match(probe, start, end):
    """Prefer slow controls, then the one with the largest actual overlap."""
    best = (False, 0)
    sample = None
    for s in probe:
        common = overlap(start, end, s["write_start_ns"], s["sync_end_ns"])
        score = (s["write_ns"] + s["sync_ns"] > SLOW_NS, common)
        if common and score > best:
            best, sample = score, s
    return best[0], best[1], sample


def check_io(r):
    # Each successful commit finishes with exactly one full remainder write.
    calls = r["journal_write_calls"]
    check(calls == 1 + r["journal_write_short"] + r["journal_write_eintr"] and
          r["journal_write_bytes"] > 0, "Incomplete journal write")
    start, longest = r["journal_longest_start_ns"], r["journal_longest_ns"]
    check(r["append0"] <= start <= start + longest <= r["append1"] and
          longest <= r["journal_write_ns"] <= r["append1"] - r["append0"],
          "Write outside append")
    if calls == 1:
        check(longest == r["journal_write_ns"], "Inconsistent single write duration")


def describe(work):
    samples = read(work / "sentinel.csv")
    validate_probe(samples)
    summaries, events = [], []
    related = set()

    def observe(trial, mix, batches, bounds):
        # Keep the warmup. The slowest batch may run across a window boundary.
        groups = list(batches)
        origin = groups[0]["origin"]
        check(samples[0]["write_start_ns"] <= origin and bounds[-1] <= samples[-1]["sync_end_ns"],
              "Control does not span replay")
        probe = [s for s in samples if s["write_start_ns"] < bounds[-1] and s["sync_end_ns"] > origin]
        check(probe, "Control missed entire replay")
        related.update(s["sample"] for s in probe if s["write_ns"] + s["sync_ns"] > SLOW_NS)
        for r in groups:
            check_io(r)
        for phase, start_key, duration_key, cpu_key, outer in (
                ("write", "journal_longest_start_ns", "journal_longest_ns",
                 "journal_write_cpu_ns", ("append0", "append1")),
                ("fsync", "data_fsync_start_ns", "data_fsync_ns",
                 "data_fsync_cpu_ns", ("sync0", "meta0"))):
            # Report the single longest syscall per batch. On a short or
            # interrupted append CPU time and byte counts span all attempts.
            durations = distribution(r[duration_key] for r in groups)
            matched = 0
            peak = max(groups, key=lambda r: r[duration_key])
            for r in groups:
                duration = r[duration_key]
                elapsed = r[outer[1]] - r[outer[0]]
                if r is not peak and elapsed <= SLOW_NS:
                    continue
                start = r[start_key]
                end = start + duration
                slow, common, s = match(probe, start, end)
                if s:
                    related.add(s["sample"])
                matched += int(duration > SLOW_NS and slow)
                events.append(dict(workload=mix, phase=phase, batch=r["batch"],
                                   window=bisect_right(bounds, start), start_ns=start,
                                   outer_ns=elapsed, syscall_ns=duration, cpu_ns=r[cpu_key],
                                   bytes=r["journal_write_bytes" if phase == "write" else "data_write_bytes"],
                                   attempts=r["journal_write_calls" if phase == "write" else "data_fsync_calls"],
                                   control_sample=s["sample"] if s else "", overlap_ns=common,
                                   control_end_delta_ns=s["sync_end_ns"] - end if s else ""))
            summary = dict(workload=mix, phase=phase, **durations, slow_overlaps=matched)
            if phase == "write":
                summary.update(short_writes=sum(r["journal_write_short"] for r in groups),
                               interrupted=sum(r["journal_write_eintr"] for r in groups))
            summaries.append(summary)
        summaries.append(dict(workload=mix, phase="control",
                              **distribution(s["write_ns"] + s["sync_ns"] for s in probe)))

    out = work / "trials"
    write_trace.main(out, observe)
    check([s["workload"] for s in summaries if s["phase"] == "control"] == ["A", "B"],
          "Expected exactly one A/B replay")
    save(out / "io.csv", summaries)
    save(out / "io-events.csv", events)
    save(out / "control.csv", [samples[i] for i in sorted(related)], list(samples[0]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("--verify", action="store_true", help="replay saved counters only")
    args = parser.parse_args()
    run(args.work.resolve(), args.verify)
    describe(args.work.resolve())
