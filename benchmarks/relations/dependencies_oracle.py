#!/usr/bin/env python3
"""Derive aggregate inputs from the reading fixture, independently of either engine."""
import argparse
from collections import defaultdict
from pathlib import Path

from negation_oracle import reading_rows
from prepare import edn


def answers(directory, size):
    reduced = defaultdict(lambda: [0, 0])
    chain = defaultdict(lambda: [0, 0])
    hidden = defaultdict(lambda: [0, 0])
    first_overlap = second_overlap = removed = merged = multi = 0
    for i, (_, rank, tag, region) in enumerate(reading_rows(size)):
        owner = 1 + (73 * i) % 128
        name = ("north", "east", "south", "west")[(13 * owner) % 4] + "-group"
        units = (11 * i) % 61 if i % 13 else None
        # Each iteration has its own reading ID. Duplicate elimination on
        # a basis containing that ID can therefore be modeled per reading.
        if 7 <= rank <= 38 and region != "east":
            metrics = set()
            if units is not None:
                metrics.add(units)
            if tag == 5:
                merged += rank in metrics
                metrics.add(rank)
            if metrics:
                multi += len(metrics) == 2
                reduced[name][0] += sum(metrics)
                reduced[name][1] += len(metrics)
        if rank > 81 and (tag == 2 or region != "west"):
            first_overlap += tag == 2 and region != "west"
            available = units is not None and name != "south-group"
            if tag == 13 or available:
                second_overlap += tag == 13 and available
                chain[name][0] += 1
                chain[name][1] += rank
        if rank < 19:
            # The rank arm always matches. A second, different value is
            # absent from the aggregate basis, so contributes nothing.
            removed += units is not None and units != rank
            key = f"tag-{tag}"
            hidden[key][0] += rank
            hidden[key][1] += 1
    for name, groups in (("reduced-rollup", reduced), ("heldout-chain-rollup", chain),
                         ("hidden-alternatives", hidden)):
        with (directory / f"{name}.edn").open("x") as out:
            out.write(edn([(k, *v) for k, v in sorted(groups.items())]) + "\n")
    print(size, merged, multi, first_overlap, second_overlap, removed, sep=",")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    answers(args.directory, int((args.directory / "readings.txt").read_text()))


if __name__ == "__main__":
    main()
