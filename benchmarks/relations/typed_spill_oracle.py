#!/usr/bin/env python3
"""Derive the repeated witness aggregate from the immutable binary facts."""
import argparse
from collections import Counter
from pathlib import Path
from liveness_facts_oracle import read_attributes
from prepare import edn


def verify(directory, output):
    _, _, _, regions, owners, ranks, tags, _ = read_attributes(directory)
    basis = {(tags[e], rank, owners[e], regions[owners[e]]) for e, rank in ranks.items()}
    counts, totals = Counter(), Counter()
    for tag, rank, _, _ in basis:
        counts[tag] += 1
        totals[tag] += rank
    answer = edn([(tag, totals[tag], counts[tag]) for tag in sorted(counts)]) + "\n"
    if output.exists():
        assert output.read_text() == answer
    else:
        with output.open("x") as dest:
            dest.write(answer)
    print(directory.name, len(ranks), len(basis), len(counts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    verify(args.directory, args.output)
