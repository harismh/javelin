#!/usr/bin/env python3
"""Generate unique disjunction answers and count readings with two witnesses."""
import argparse
from pathlib import Path

from negation_oracle import reading_rows


def write_answer(directory, size, name, second):
    rows = overlap = 0
    with (directory / f"{name}.edn").open("x") as out:
        out.write("[")
        for i, (eid, rank, tag, region) in enumerate(reading_rows(size)):
            if rank < 9:
                continue
            left, right = tag == 5, second(i, region)
            if left or right:
                # The generated entity ID is strictly increasing, so every
                # included reading contributes exactly one distinct tuple.
                assert eid == i + 1001
                if rows:
                    out.write(" ")
                out.write(f"[{eid} {rank}]")
                rows += 1
                overlap += left and right
        out.write("]\n")
    print(size, name, rows, overlap, sep=",")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    size = int((args.directory / "readings.txt").read_text())
    write_answer(args.directory, size, "overlap-or", lambda i, region: i % 13 != 0)
    write_answer(args.directory, size, "reference-or-join", lambda i, region: region == "west")


if __name__ == "__main__":
    main()
