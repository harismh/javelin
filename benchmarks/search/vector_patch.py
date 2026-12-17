#!/usr/bin/env python3
"""Compare graph publication and restart with a fixed edit schedule."""
import argparse
import csv
from pathlib import Path
import subprocess
import tempfile
import time

from benchmark import footprint


def run(binary, work, rows, repairs, width):
    with tempfile.TemporaryDirectory(dir=work) as scratch, tempfile.TemporaryFile(mode="w+") as out:
        path = Path(scratch) / "store"
        with subprocess.Popen(
            [binary, path, str(rows), str(repairs), str(width)], stdout=out, text=True
        ) as proc:
            peak = None
            deadline = time.monotonic() + 300
            while True:
                try:
                    proc.wait(timeout=0.05)
                    break
                except subprocess.TimeoutExpired:
                    if time.monotonic() >= deadline:
                        proc.kill()
                        proc.wait()
                        raise TimeoutError(binary)
                    try:
                        reading = footprint(proc.pid)
                    except RuntimeError:
                        reading = None
                    if reading is not None:
                        peak = max(peak or 0, reading)
        out.seek(0)
        raw = list(csv.reader(out))
        if proc.returncode:
            raise RuntimeError(f"{binary} exited {proc.returncode}: {raw[-5:]}")
        publishes = [row[1:] for row in raw if row[0] == "repair"]
        opens = [row[1:] for row in raw if row[0] == "reopened"]
        if len(publishes) != repairs or len(opens) != 1:
            raise RuntimeError(f"Expected {repairs} repairs and one verified reopen")
        disk = sum(p.stat().st_blocks * 512 for p in path.iterdir() if p.is_file())
        return publishes, [*opens[0], peak, disk]


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("m11", type=Path)
    cli.add_argument("m12", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--labels", nargs=2, default=["m11", "m12"])
    cli.add_argument("--rows", type=int, default=1024)
    cli.add_argument("--cycles", type=int, nargs="+", default=[32, 40])
    cli.add_argument("--width", type=int, default=16)
    cli.add_argument("--trials", type=int, default=2)
    args = cli.parse_args()
    if min(args.rows, args.width, args.trials, *args.cycles) <= 0 or args.width > min(args.rows, 64):
        cli.error("Require positive sizes and a repair width within the 64-edit admission cap")
    args.output.mkdir(parents=True, exist_ok=False)
    with (args.output / "repairs.csv").open("w", newline="") as records, (
        args.output / "reopen.csv"
    ).open("w", newline="") as reopens:
        record, reopen = csv.writer(records, lineterminator="\n"), csv.writer(reopens, lineterminator="\n")
        record.writerow(("cycles", "trial", "mode", "repair", "kind", "depth", "graph_bytes",
                         "edit_wal_bytes", "publish_wal_bytes", "prepare_ns", "publish_ns", "encode_ns"))
        reopen.writerow(("cycles", "trial", "mode", "open_ns", "depth", "wal_bytes",
                         "physical_peak_bytes", "allocated_file_bytes"))
        for cycles in args.cycles:
            for trial in range(1, args.trials + 1):
                arms = list(zip(args.labels, (args.m11, args.m12)))
                for mode, binary in arms if trial % 2 else reversed(arms):
                    print(f"{mode} {cycles} repairs trial {trial}", flush=True)
                    publications, opening = run(binary.resolve(), args.output,
                                                args.rows, cycles, args.width)
                    record.writerows([cycles, trial, mode, *row] for row in publications)
                    reopen.writerow([cycles, trial, mode, *opening])
                    records.flush()
                    reopens.flush()


if __name__ == "__main__":
    main()
