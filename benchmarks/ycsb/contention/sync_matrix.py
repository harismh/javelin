#!/usr/bin/env python3
"""Bracket the Datalog A/B write diagnostic with matched, isolated file controls."""
import argparse
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def run(work, device):
    matrix = [sys.executable, "-B", HERE / "matrix.py", work, "trials", "application",
              "full", "trace", "datalevin", "--runs", "2", "--window-ms", "5000"]
    if not device:
        subprocess.run([*matrix, "--verify"], check=True)
        return

    def control(side):
        with (work / f"control-{side}.csv").open("x") as stream:
            subprocess.run([work / "sync-control", work / "scratch-file", "1200"],
                           stdout=stream, check=True)

    # A resumed matrix would mix traces from different sampler sessions.
    if (work / "trials").exists():
        raise FileExistsError("Use a fresh work directory or --verify")
    with (work / "disk.csv").open("x") as log, subprocess.Popen(
            [work / "disk-sample", device], stdin=subprocess.PIPE, stdout=log) as sampler:
        try:
            control("before")
            if sampler.poll() is not None:
                raise RuntimeError("Disk sampler stopped")
            subprocess.run(matrix, check=True)
            control("after")
        finally:
            sampler.stdin.close()
            if sampler.wait():
                raise RuntimeError("Disk sampler failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--device", help="macOS whole disk backing the work directory")
    mode.add_argument("--verify", action="store_true", help="replay saved counters only")
    args = parser.parse_args()
    run(args.work.resolve(), args.device)
