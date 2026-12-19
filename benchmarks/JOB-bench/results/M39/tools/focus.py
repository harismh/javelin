#!/usr/bin/env python3
"""Verify and summarize the paired six-query segmentation diagnostic."""
import argparse
import csv
from pathlib import Path
import re
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "jank"))
import benchmark as job

QUERIES = ("25a", "31c", "10a", "10c", "12a", "16a")
ARMS = ("legacy", "segmented")
ROUNDS = 12


def summarize(raw, output):
    _, reference = job.inputs()
    oracle = {q: rows for q, (_, rows) in job.observations(reference.decode().splitlines()).items()}
    plans, work, timing = {}, {}, {}
    sequence = []
    lines = raw.read_text().splitlines()
    assert lines[-1] == "{:kind :done, :queries 6, :rounds 12}"
    plan = re.compile(r'\{:kind :plan, :arm :([a-z]+), :query "([^"]+)", :method :([a-z-]+), '
                      r':aliases (\d+), :domain-rows (\d+), :attributes (\d+), :physical-intervals (\d+)\}')
    trace = re.compile(r'\{:kind :work, :arm :([a-z]+), :query "([^"]+)", :piece-requests (\d+), '
                       r':piece-slices (\d+), :mask-allocations (\d+), :mask-rows (\d+)\}')
    timed = re.compile(r'\{:kind :timing, :round (\d+), :arm :([a-z]+), :query "([^"]+)", '
                       r':elapsed-ns (\d+), :rows (\[.*\])\}')
    for line in lines[:-1]:
        if m := plan.fullmatch(line):
            arm, q, method, *data = m.groups()
            assert method == "semijoin-minima"
            assert (arm, q) not in plans
            plans[(arm, q)] = tuple(map(int, data))
        elif m := trace.fullmatch(line):
            arm, q, *data = m.groups()
            assert (arm, q) not in work
            work[(arm, q)] = tuple(map(int, data))
        elif m := timed.fullmatch(line):
            round_text, arm, q, elapsed, rows = m.groups()
            n = int(round_text)
            assert rows == oracle[q] and int(elapsed) > 0
            assert (n, arm, q) not in timing
            timing[(n, arm, q)] = int(elapsed) / 1e6
            sequence.append((n, arm, q))
        else:
            raise ValueError(f"Unexpected control row {line[:120]}")
    assert set(plans) == set(work) == {(arm, q) for arm in ARMS for q in QUERIES}
    assert sequence == [
        (n, arm, q)
        for n in range(ROUNDS)
        for q in QUERIES
        for arm in (ARMS if n % 2 == 0 else tuple(reversed(ARMS)))
    ]
    with output.open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow([
            "query", "legacy_ms", "segmented_ms", "segmented_over_legacy",
            "legacy_aliases", "segmented_aliases", "legacy_domain_rows", "segmented_domain_rows",
            "legacy_attributes", "segmented_attributes", "legacy_physical_intervals", "segmented_physical_intervals",
            "legacy_piece_requests", "segmented_piece_requests", "legacy_piece_slices", "segmented_piece_slices",
            "legacy_mask_allocations", "segmented_mask_allocations", "legacy_mask_rows", "segmented_mask_rows",
        ])
        for q in QUERIES:
            a, b = [median(timing[(n, arm, q)] for n in range(ROUNDS)) for arm in ARMS]
            p = list(zip(*(plans[(arm, q)] for arm in ARMS)))
            w = list(zip(*(work[(arm, q)] for arm in ARMS)))
            writer.writerow([q, f"{a:.6f}", f"{b:.6f}", f"{b/a:.6f}",
                             *(value for pair in p + w for value in pair)])
    print(f"Verified {len(timing)} timed answers, 12 plans and 12 work traces.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    summarize(args.raw, args.output)
