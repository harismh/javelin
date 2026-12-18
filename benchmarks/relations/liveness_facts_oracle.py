#!/usr/bin/env python3
"""Cross-check sealed branch-liveness answers from the actual binary fact stream."""
import argparse
from collections import Counter
from pathlib import Path
import re
import struct


def read_attributes(directory):
    kinds = [line.split("\t")[1] for line in (directory / "schema.tsv").read_text().splitlines()]
    attributes = [{} for _ in kinds]
    with (directory / "facts.bin").open("rb") as source:
        while header := source.read(9):
            entity, attr = struct.unpack(">QB", header)
            if kinds[attr] == "s":
                size = struct.unpack(">I", source.read(4))[0]
                value = source.read(size).decode()
            else:
                value = struct.unpack(">q", source.read(8))[0]
            assert entity not in attributes[attr]
            attributes[attr][entity] = value
    return attributes


def verify(directory):
    groups, teams, _, regions, owners, scores, tags, units = read_attributes(directory)
    size = int((directory / "readings.txt").read_text())
    assert len(scores) == size
    relations = {name: set() for name in ("gate", "join", "with", "rank")}
    for entity, score in scores.items():
        tag, person = tags[entity], owners[entity]
        unit, region = units.get(entity), regions[person]
        if score < 36:
            left = [] if unit is None or tag == "tag-8" else [unit]
            right = [score] if region == "north" else []
            for witness in set(left + right):
                relations["gate"].add((tag, entity, score))
                relations["with"].add((tag, entity, score, witness))
                relations["rank"].add((tag, score))
        if score > 74:
            left = [] if unit is None or region == "east" else [unit]
            right = [score] if tag == "tag-9" else []
            for _ in set(left + right):
                relations["join"].add((groups[teams[person]], entity, score))
    for name, case in (("gate", "heldout-gate"), ("join", "heldout-join"),
                       ("with", "with-witness"), ("rank", "shared-ranks")):
        counts, totals = Counter(), Counter()
        for row in relations[name]:
            counts[row[0]] += 1
            totals[row[0]] += row[1 if name == "rank" else 2]
        actual = [(key, counts[key], totals[key]) if name == "join"
                  else (key, totals[key], counts[key]) for key in sorted(counts)]
        expected = [(label, int(a), int(b)) for label, a, b in re.findall(
            r'\["([\w-]+)" (-?\d+) (-?\d+)\]', (directory / f"{case}.edn").read_text())]
        assert actual == expected, (size, case, actual, expected)
        print(size, name, len(relations[name]), len(actual))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    verify(parser.parse_args().directory)


if __name__ == "__main__":
    main()
