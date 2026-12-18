#!/usr/bin/env python3
"""Compute branch liveness answers independently of both Datalog engines."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path

from negation_oracle import reading_rows
from prepare import edn


def answers(directory, size):
    gate = defaultdict(lambda: [0, 0])
    join = defaultdict(lambda: [0, 0])
    witnesses = defaultdict(lambda: [0, 0])
    ranks = defaultdict(set)
    gate_arms, join_arms = Counter(), Counter()
    for i, (_, rank, tag, region) in enumerate(reading_rows(size)):
        units = (11 * i) % 61 if i % 13 else None
        if rank < 36:
            left = units is not None and tag != 8
            right = region == "north"
            gate_arms[left, right] += 1
            if left or right:
                key = f"tag-{tag}"
                gate[key][0] += rank
                gate[key][1] += 1
                # With the witness retained, two different values count
                # separately, and equal values still count only once.
                count = 2 if left and right and units != rank else 1
                witnesses[key][0] += rank * count
                witnesses[key][1] += count
                ranks[key].add(rank)
        if rank > 74:
            left = units is not None and region != "east"
            right = tag == 9
            join_arms[left, right] += 1
            if left or right:
                owner = 1 + (73 * i) % 128
                label = ("north", "east", "south", "west")[(13 * owner) % 4] + "-group"
                join[label][0] += 1
                join[label][1] += rank
    shared = {key: (sum(values), len(values)) for key, values in ranks.items()}
    for name, groups in (("heldout-gate", gate), ("heldout-join", join),
                         ("with-witness", witnesses), ("shared-ranks", shared)):
        with (directory / f"{name}.edn").open("x") as out:
            out.write(edn([(key, *values) for key, values in sorted(groups.items())]) + "\n")
    for name, counts in (("heldout-gate", gate_arms), ("heldout-join", join_arms)):
        print(size, name, counts[False, False], counts[True, False],
              counts[False, True], counts[True, True], sep=",")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    answers(args.directory, int((args.directory / "readings.txt").read_text()))


if __name__ == "__main__":
    main()
