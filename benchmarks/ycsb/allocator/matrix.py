"""Time three BDWGC entry points with 1–14 workers or summarize saved AOT output."""
import argparse
import csv
from pathlib import Path
import re
from statistics import median
import subprocess

KINDS = ("thread-local", "global-free-list", "worker-list")
WORKERS = range(1, 15)
ITEMS = 100_000
SIZE = 88


def cases():
    for r in range(3):
        for width in WORKERS if r % 2 == 0 else reversed(WORKERS):
            for kind in KINDS[r:] + KINDS[:r]:
                yield kind, width, r + 1


def run(binary, path):
    with path.open("x") as out:
        for kind, width, r in cases():
            line = subprocess.check_output(
                [binary, kind, str(width), str(ITEMS), str(r), str(SIZE)], text=True)
            if not line.startswith("{:") or len(line.splitlines()) != 1:
                raise ValueError(line)
            out.write(line)
            out.flush()


def summarize(path):
    rates = {(k, w): [] for k in KINDS for w in WORKERS}
    for (kind, width, r), line in zip(cases(), path.read_text().splitlines(), strict=True):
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
        for w in WORKERS:
            writer.writerow([w, *(round(median(rates[k, w])) for k in KINDS)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--binary", type=Path, help="Start a fresh process for each case")
    args = parser.parse_args()
    if args.binary:
        run(args.binary.resolve(), args.path)
    summarize(args.path)
