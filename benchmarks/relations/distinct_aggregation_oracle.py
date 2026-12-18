#!/usr/bin/env python3
"""Derive M27 expected grouped relations from the canonical binary facts."""
import argparse
from collections import Counter
from pathlib import Path
from liveness_facts_oracle import read_attributes
from prepare import edn


def answers(directory):
    _, _, _, regions, owners, ranks, tags, units = read_attributes(directory)
    relations = {
        "region-ranks": {(regions[owners[e]], rank, tags[e])
                         for e, rank in ranks.items() if rank < 75},
        "owner-witnesses": {(tags[e], ranks[e], value, owners[e]) for e, value in units.items()},
        "north-ranks": {(tags[e], rank) for e, rank in ranks.items() if regions[owners[e]] == "north"},
        "skewed-regions": {(regions[owners[e]], rank + 17, tags[e]) for e, rank in ranks.items()
                           if tags[e] == "tag-0" or regions[owners[e]] == "north"},
    }
    for case, basis in relations.items():
        count, total = Counter(), Counter()
        for row in basis:
            count[row[0]] += 1
            total[row[0]] += row[1]
        result = [(group, total[group], count[group]) for group in sorted(count)]
        print(directory.name, case, len(ranks), len(basis), len(result))
        yield case, edn(result) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--case", help="Create or verify only the selected answer file")
    args = parser.parse_args()
    for case, answer in answers(args.directory):
        if args.case and args.case != case:
            continue
        dest = args.directory / f"{case}.edn"
        if args.verify:
            assert dest.read_text() == answer, dest
        else:
            with dest.open("x") as out:
                out.write(answer)
