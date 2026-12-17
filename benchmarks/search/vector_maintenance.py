#!/usr/bin/env python3
"""Summarize the opt-in maintenance phase traces from vector-replica-bench."""
import argparse
import csv
from pathlib import Path
from statistics import median
import sys

from vector_replica import p99


def summarize(path):
    runs, inputs = {}, {}
    starts = []
    verified = 0
    with path.open(newline="") as raw:
        for row in csv.reader(raw):
            if not row:
                continue
            if row[0] == "phase-time":
                _, repair, phase, start, end, cpu, ids = row
                runs.setdefault(phase, []).append((int(repair), int(start), int(end), int(cpu), int(ids)))
            elif row[0] == "repair-input":
                _, repair, start, residual = row
                inputs[int(repair)] = (int(start), int(residual))
            elif row[0] == "write" and row[-1] == "overload":
                starts.append(int(row[1]))
            elif row[0] == "verified":
                verified += 1
    graph = runs.get("graph", [])
    if (verified != 1 or not graph or {stamp for stamp, *_ in graph} != inputs.keys()
            or len(graph) != len(inputs) or any(count <= 0 for _, _, _, _, count in graph)):
        raise ValueError(f"Incomplete maintenance trace in {path}")
    return [
        dict(trace=path.name, phase=phase, calls=len(samples),
             median_edits=median(n for _, _, _, _, n in samples) if phase == "graph" else None,
             wall_p50_ms=median(end - start for _, start, end, _, _ in samples) / 1e6,
             wall_p99_ms=p99([end - start for _, start, end, _, _ in samples], 1e6),
             cpu_p50_ms=median(cpu for _, _, _, cpu, _ in samples) / 1e6,
             cpu_p99_ms=p99([cpu for _, _, _, cpu, _ in samples], 1e6),
             cpu_per_edit_p50_ms=median(cpu / n for _, _, _, cpu, n in samples) / 1e6
             if phase == "graph" else None,
             refusal_starts_in_phase=sum(any(a <= t <= b for _, a, b, _, _ in samples) for t in starts),
             refusals_total=len(starts))
        for phase, samples in sorted(runs.items())
    ]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("log", type=Path, nargs="+")
    args = p.parse_args()
    rows = [row for path in args.log for row in summarize(path)]
    out = csv.DictWriter(sys.stdout, fieldnames=rows[0], lineterminator="\n")
    out.writeheader()
    out.writerows(rows)


if __name__ == "__main__":
    main()
