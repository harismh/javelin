"""Time three BDWGC entry points with up to eight workers by default."""
import argparse
import csv
from pathlib import Path
import re
from statistics import median
import subprocess

KINDS = ("thread-local", "global-free-list", "worker-list")
ITEMS = 100_000
SIZE = 88


def cases(workers):
    for r in range(3):
        for width in workers if r % 2 == 0 else reversed(workers):
            for kind in KINDS[r:] + KINDS[:r]:
                yield kind, width, r + 1


def run(binary, path, workers):
    with path.open("x") as out:
        for kind, width, r in cases(workers):
            line = subprocess.check_output(
                [binary, kind, str(width), str(ITEMS), str(r), str(SIZE)], text=True)
            if not line.startswith("{:") or len(line.splitlines()) != 1:
                raise ValueError(line)
            out.write(line)
            out.flush()


def summarize(path, workers=None):
    lines = path.read_text().splitlines()
    if workers is None:
        # Archived runs can include more workers than the current default.
        widths = len(lines) // (3 * len(KINDS))
        if not widths:
            raise ValueError("Empty or incomplete allocator recording")
        workers = range(1, widths + 1)
    rates = {(k, w): [] for k in KINDS for w in workers}
    for (kind, width, r), line in zip(cases(workers), lines, strict=True):
        values = {k: int(n) for k, n in re.findall(r":([a-z-]+) (\d+)(?=[,}])", line)}
        required = {"workers": width, "registered": width, "barrier-ready": width, "round": r,
                    "request-bytes": SIZE, "items": ITEMS * width}
        if (f':kind "{kind}"' not in line or values["elapsed-ns"] <= 0 or
                not required.items() <= values.items()):
            raise ValueError(f"Invalid probe result {line}")
        rates[kind, width].append(1e9 * values["items"] / values["elapsed-ns"])
    with path.with_suffix(".csv").open("w") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["workers", *KINDS])
        for w in workers:
            writer.writerow([w, *(round(median(rates[k, w])) for k in KINDS)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--binary", type=Path, help="Start a fresh process for each case")
    parser.add_argument("--max-workers", type=int, help="Largest worker count (default 8 for new runs)")
    args = parser.parse_args()
    if args.max_workers is not None and args.max_workers < 1:
        parser.error("--max-workers must be positive")
    workers = range(1, args.max_workers + 1) if args.max_workers else None
    if args.binary:
        workers = workers or range(1, 9)
        run(args.binary.resolve(), args.path, workers)
    summarize(args.path, workers)
