"""Measure paired backup and restore on the same two journaled column revisions."""
import argparse
import csv
from pathlib import Path
import subprocess

FIELDS = ("generation", "revision", "copy_ns", "files_ns", "copy_bytes", "files_added_bytes",
          "reused_bytes", "new_blocks", "reused_blocks", "copy_restore_ns", "files_restore_ns")


def run(binary, root, order):
    root.mkdir()
    lines = subprocess.check_output([binary, root, order], text=True).splitlines()
    if len(lines) != 3 or lines[-1] != "COLUMN-BACKUP-OK":
        raise ValueError(f"Missing restore verification in {root}: {lines[-3:]}")
    rows = [list(map(int, row)) for row in csv.reader(lines[:-1])]
    if any(len(row) != len(FIELDS) for row in rows) or [r[:2] for r in rows] != [[0, 1], [1, 3]]:
        raise ValueError(f"Unexpected measurements in {root}")
    # Count actual retained lengths once across generations, including manifests.
    length = sum(p.stat().st_size for directory in ("objects", "first-files", "next-files")
                 for p in (root / directory).iterdir())
    if length != sum(r[FIELDS.index("files_added_bytes")] for r in rows):
        raise ValueError(f"External file lengths disagree in {root}")
    for row, generation in zip(rows, ("first", "next")):
        length = sum(p.stat().st_size for p in (root / f"{generation}-copy").iterdir())
        if length != row[FIELDS.index("copy_bytes")]:
            raise ValueError(f"Copy lengths disagree in {root}")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--rounds", type=int, default=4)
    args = parser.parse_args()
    if args.rounds < 2 or args.rounds % 2:
        parser.error("Use an even number of rounds to balance capture and restore order")
    args.directory.mkdir()
    output = args.directory / "columns.csv"
    with output.open("x", newline="") as dest:
        writer = csv.writer(dest, lineterminator="\n")
        writer.writerow(("trial", "first", *FIELDS))
        for n in range(1, args.rounds + 1):
            order = "copy" if n % 2 else "files"
            for row in run(args.binary.resolve(), args.directory / str(n), order):
                writer.writerow([n, order, *row])
    print(f"Verified {args.rounds * 2} paired captures and restores in {output}")


if __name__ == "__main__":
    main()
