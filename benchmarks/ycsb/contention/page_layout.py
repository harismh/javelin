#!/usr/bin/env python3
"""Compare physical pages, including every fold, on fresh native DLMDB stores."""
import csv
from math import ceil
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from write_trace import check


def measure(binary, rows, width, clustered):
    with TemporaryDirectory(dir=binary.parent) as tmp:
        trace = Path(tmp) / "trace.csv"
        subprocess.run([binary, Path(tmp) / "store", str(rows), str(width), str(int(clustered))],
                       env=dict(os.environ, JAVELIN_WRITE_TRACE=str(trace)), check=True)
        with trace.open() as stream:
            records = list(csv.DictReader(stream))
    pages = [int(r["data_write_pages"]) for r in records]
    check(len(records) == 512 and all(
        int(r["request"]) == int(r["batch"]) == i and int(r["data_fsync_calls"]) == 1 and
        int(r["data_write_bytes"]) == 16384 * pages[i - 1] > 0
        for i, r in enumerate(records, 1)), "Incomplete page control")
    folds = pages[63::64] if clustered else []
    pages.sort()
    return [rows, width, "clustered" if clustered else "direct", 16384, len(pages), len(folds),
            sum(pages), pages[ceil(len(pages) * .5) - 1], pages[ceil(len(pages) * .99) - 1],
            pages[-1], sum(folds), max(folds, default=0)]


if __name__ == "__main__":
    binary = Path(sys.argv[1]).resolve()
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["rows", "width", "layout", "page_bytes", "groups", "folds", "total_pages",
                     "p50_pages", "p99_pages", "max_pages", "fold_pages_sum", "fold_pages_max"])
    for rows in (256, 10000, 20000):
        for width in (1, 4, 5, 8):
            for clustered in (False, True):
                writer.writerow(measure(binary, rows, width, clustered))
