#!/usr/bin/env python3
"""Profile snapshot readers in a separate, untimed macOS replay."""
import argparse
from collections import Counter
import csv
from pathlib import Path
import re
import subprocess
import time

from benchmark import check, digest
from snapshots import PATHS, REFERENCE, cases


def count_stacks(path, workers):
    """Count worker samples once per category, even with nested allocator calls."""
    counts = Counter()
    stack = {}
    worker = False
    readers = set()
    for line in path.read_text().split("Total number in stack")[0].splitlines():
        thread = re.match(r"^    (\d+) Thread_(\d+)(.*)", line)
        if thread:
            # The main queue and GC marker threads have names. Verify that
            # all unnamed workers actually reached the read loop.
            worker = not thread[3].strip()
            stack.clear()
            if worker:
                tid = thread[2]
                counts["workers"] += 1
                counts["samples"] += int(thread[1])
        elif worker:
            frame = re.match(r"^([ !+|:]+)(\d+) (\S+)", line)
            if frame:
                depth, n, name = len(frame[1]), int(frame[2]), frame[3]
                stack = {d: s for d, s in stack.items() if d < depth}
                stack[depth] = name
                if name.startswith("snapshot_bench$read_loop_"):
                    readers.add(tid)
                if name.startswith("javelin_query_projection$projected_"):
                    counts["projected"] += n
                if name == "semop" and "mdb_txn_renew0" in stack.values():
                    counts["reader_semaphore"] += n
                if name == "__psynch_mutexwait":
                    counts["mutex_wait"] += n
                    if any(s.startswith(("GC_malloc", "GC_generic_malloc")) for s in stack.values()):
                        counts["allocator_wait"] += n
                        if "GC_generic_malloc_many" in stack.values():
                            counts["allocator_refill"] += n
                        if any(s.startswith("javelin_core$q_") for s in stack.values()):
                            counts["allocator_in_query"] += n
                        if any(s.startswith("javelin_query_projection$projected_") for s in stack.values()):
                            counts["allocator_in_projected"] += n
                        elif any(s.startswith("javelin_query_projection$lookup_prepared_")
                                 for s in stack.values()):
                            counts["allocator_in_lookup_only"] += n
                    elif any(s.startswith(("javelin_lmdb$locked_", "javelin_lmdb$committed_id_",
                                           "javelin_lmdb$guarded_probe_id_"))
                             for s in stack.values()):
                        counts["lmdb_lock"] += n
    check(counts["workers"] == len(readers) == workers, f"Unexpected worker threads in {path}")
    return counts


def profile(binary, inputs, out, repeats, workers, paths):
    for file in ("base.edn", "c-1-measured.edn"):
        check(digest(inputs / file) == REFERENCE["sha256"][file], f"Wrong input {file}")
    check(workers > 0 and repeats > 0, "Expected positive workers and repeats")
    out.mkdir(parents=True)
    samples = {}
    # Use just one width. Each pass logs after every reader has finished.
    # The last warm-up (fresh) leads into published, fresh, then pinned.
    with subprocess.Popen([binary, inputs, out, str(repeats), "1", f"{{:profile {workers}}}"],
                          stdout=subprocess.PIPE, text=True) as proc:
        try:
            plan = dict(rounds=1, widths=[workers], trace=REFERENCE["measured"])
            for r, _, path, expected in cases(plan):
                if r and path in paths:
                    sample = out / f"{path}.txt"
                    start = time.monotonic_ns()
                    subprocess.run(["/usr/bin/sample", str(proc.pid), "2", "1", "-file", sample],
                                   check=True)
                    duration = time.monotonic_ns() - start
                    samples[path] = sample
                event, label, count, elapsed = proc.stdout.readline().strip().split(",")
                check(event == "pass" and label == expected
                      and int(count) == (repeats if r else 1) * REFERENCE["measured"],
                      f"Unexpected reader pass {label}")
                if r and path in paths:
                    check(duration < int(elapsed), f"Profile too long for {path}. Increase --repeats")
            check(proc.stdout.readline().startswith("verified,") and proc.wait() == 0,
                  "Unverified snapshot replay")
        finally:
            if proc.poll() is None:
                proc.terminate()
    return {p: count_stacks(sample, workers) for p, sample in samples.items()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--repeats", type=int, required=True)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--paths", nargs="+", choices=PATHS, default=["pinned"])
    args = parser.parse_args()
    results = profile(args.binary.resolve(), args.inputs.resolve(), args.output.resolve(),
                      args.repeats, args.workers, args.paths)
    with (args.output / "profile.csv").open("w") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        keys = ["workers", "samples", "mutex_wait", "allocator_wait", "projected",
                "allocator_in_query", "allocator_in_projected", "allocator_in_lookup_only",
                "allocator_refill", "lmdb_lock", "reader_semaphore"]
        writer.writerow(["path", "repeats", *keys])
        for path, counts in results.items():
            writer.writerow([path, args.repeats, *(counts[k] for k in keys)])
            print(path, counts)
