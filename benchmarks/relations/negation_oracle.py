#!/usr/bin/env python3
"""Derive the anti-join answers independently from canonical fixture rows."""
import argparse
from pathlib import Path


def reading_rows(size):
    regions = ("north", "east", "south", "west")
    for i in range(size):
        owner = (i * 73) % 128 + 1
        yield i + 1001, (i * 37) % 103, (i * 53) % 19, regions[(owner * 7) % 4]


def write_answer(directory, name, size, keep):
    with (directory / f"{name}.edn").open("x") as out:
        out.write("[")
        sep = ""
        for eid, rank, tag, region in reading_rows(size):
            if rank >= 9 and keep(tag, region):
                out.write(f"{sep}[{eid} {rank}]")
                sep = " "
        out.write("]\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    size = int((args.directory / "readings.txt").read_text())
    for name, keep in (
        ("exclude-literal", lambda tag, region: tag != 5),
        ("exclude-input", lambda tag, region: tag != 7),
        ("reference-anti", lambda tag, region: region != "west"),
        ("unsupported-negation", lambda tag, region: tag not in {5, 7}),
    ):
        write_answer(args.directory, name, size, keep)


if __name__ == "__main__":
    main()
