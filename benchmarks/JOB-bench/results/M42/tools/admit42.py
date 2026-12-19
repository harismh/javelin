#!/usr/bin/env python3
"""Admit the unchanged M41 geometry, optionally pausing at revision 11."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "M41/tools"))
from scale import record
from oracle import GROUPS

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--build", required=True, type=Path)
    parser.add_argument("--database", required=True, type=Path)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--n", type=int, default=152000000)
    parser.add_argument("--begin", type=int, default=1)
    parser.add_argument("--end", type=int, default=len(GROUPS))
    args = parser.parse_args()
    assert 1 <= args.begin <= args.end <= len(GROUPS)
    args.output.mkdir(parents=True, exist_ok=True)
    args.builds = {"m41": args.build}
    for group in GROUPS[args.begin-1:args.end]:
        record(args, "m41", "admit", group, f"m41-{group}")
    record(args, "m41", "layout", str(args.end), f"m41-layout-{args.end}")
