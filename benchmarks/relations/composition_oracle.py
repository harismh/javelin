#!/usr/bin/env python3
"""Write distinct branch results and grouped totals from the reading fixture."""
import argparse
from collections import defaultdict
from pathlib import Path

from negation_oracle import reading_rows
from prepare import edn


def answers(directory, size):
    totals = defaultdict(lambda: [0, 0])
    stats = {name: [0, 0, 0] for name in ("reading-values", "owner-region", "heldout-rollup")}

    def union(name, left, right):
        values = {v for v in (left, right) if v is not None}
        tally = stats[name]
        tally[0] += len(values)
        tally[1] += left is not None and left == right
        tally[2] += len(values) == 2
        return sorted(values)

    with ((directory / "reading-values.edn").open("x") as readings,
          (directory / "owner-region.edn").open("x") as owners):
        readings.write("[")
        owners.write("[")
        for i, (eid, rank, tag, region) in enumerate(reading_rows(size)):
            owner = 1 + (73 * i) % 128
            units = (11 * i) % 61 if i % 13 else None
            if rank <= 31:
                for value in union("reading-values", rank, units):
                    readings.write(f"[{eid} {value}] ")
            if rank >= 59:
                for value in union("owner-region", owner if tag == 5 else None,
                                   owner if region != "west" else None):
                    owners.write(f'[{eid} {value} "{region}"] ')
            if 7 <= rank <= 38 and region != "east":
                group = ("north", "east", "south", "west")[(13 * owner) % 4]
                agg = totals[group + "-group"]
                for metric in union("heldout-rollup", units, rank if tag == 5 else None):
                    agg[0] += metric
                    agg[1] += 1
        readings.write("]\n")
        owners.write("]\n")
    with (directory / "heldout-rollup.edn").open("x") as out:
        out.write(edn([(k, s, n) for k, (s, n) in sorted(totals.items()) if n]) + "\n")
    for name, (bindings, same, different) in stats.items():
        print(size, name, bindings, same, different, sep=",")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    answers(args.directory, int((args.directory / "readings.txt").read_text()))


if __name__ == "__main__":
    main()
