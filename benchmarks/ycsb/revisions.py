#!/usr/bin/env python3
"""Run or verify the M1 retention experiment. Both arms use the same synced row store."""
import argparse
import csv
from pathlib import Path
from statistics import median
import subprocess

ROOT = Path(__file__).resolve().parents[2]
MODES = ("overlay", "versions")
ROWS, WRITES, READS = 4096, 512, 1024
ROUNDS = 5


def check(ok, message):
    if not ok:
        raise ValueError(message)


def read_run(path, mode):
    with path.open() as f:
        rows = list(csv.reader(f))
    check(rows[0] == ["run", mode, str(ROWS), str(WRITES), str(READS)] and
          rows[-1] == ["done"] and len(rows) == 10, f"Incomplete run {path}")
    record = {k: list(map(int, values)) for k, *values in rows[1:-1]}
    seed, held, released = (record[x] for x in ("seed", "held", "released"))
    live = 2 * WRITES + 1
    check(seed[1:4] == [1, 0, 1] and seed[5] == 1, f"Unexpected seed {seed}")
    check(released[1:] == [1, 0, live, 0, 1], f"Leaked old revision {released}")
    if mode == "overlay":
        check(held == [seed[0] + released[0], 2, 1, 2, 0, 2] and seed[4] == 0, f"Old file {held}")
    else:
        check(held[:4] == released[:4] and held[4] > seed[4] > 0, f"Missing history {held}")
    result = dict(ordinary_bytes=record["ordinary_mutation_bytes"][0],
                  additional_write_bytes=held[4] - seed[4],
                  held_file_bytes=held[0], held_version_bytes=held[4],
                  released_file_bytes=released[0], released_version_bytes=released[4],
                  compact_ms=record["compact_ns"][0] / 1e6)
    for tag, count in (("commit", WRITES), ("point", READS), ("range", READS)):
        n, p50, p99 = record[f"{tag}_ns"]
        check(n == count and 0 < p50 <= p99, f"Invalid {tag} samples")
        result[f"{tag}_p50_us"] = p50 / 1e3
        result[f"{tag}_p99_us"] = p99 / 1e3
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("run", "verify"))
    parser.add_argument("out", type=Path)
    parser.add_argument("--binary", type=Path, default=ROOT / "target/jank/revisions/revision-bench")
    args = parser.parse_args()
    out = args.out.resolve()
    results = {m: [] for m in MODES}
    if args.action == "run":
        out.mkdir(exist_ok=True, parents=True)
    for i in range(1, ROUNDS + 1):
        for mode in (MODES if i % 2 else reversed(MODES)):
            dest = out / f"{i}-{mode}.csv"
            if args.action == "run":
                cmd = [args.binary, out / f"{i}-{mode}-db", mode, str(ROWS), str(WRITES), str(READS)]
                with dest.open("xb") as log:
                    subprocess.run(cmd, stdout=log, check=True)
            results[mode].append(read_run(dest, mode))
    check(len({r["ordinary_bytes"] for runs in results.values() for r in runs}) == 1,
          "Different ordinary mutations")
    for mode, runs in results.items():
        print(mode, {k: median(r[k] for r in runs) for k in runs[0]})


if __name__ == "__main__":
    main()
