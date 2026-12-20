#!/usr/bin/env python3
"""Measure matched fresh-cache and warmed runner selections on a local checkout."""
import argparse
import json
from pathlib import Path
import subprocess
import time

ROOT = Path(__file__).resolve().parents[3]
FOUR = [argument for name in ("transaction", "index_build", "query", "semijoin")
        for argument in ("--focus", name)]
BATCH = [argument for name in ("transaction", "index_build", "csv", "spill_codec")
         for argument in ("--focus", name)]
ARMS = {
    "focused-jit": ["--jit", "--isolated", "--focus", "query"],
    "focused-aot": ["--focus", "query"],
    "legacy-four-jit": ["--jit", "--isolated", *FOUR],
    "legacy-four-aot": FOUR,
    "batch-isolated": ["--jit", "--isolated", *BATCH],
    "batch-jit": ["--jit", *BATCH],
    "quick-jit": ["--jit", "--isolated", "--quick"],
    "quick-aot": ["--quick"],
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arm", choices=ARMS, action="append", required=True)
    parser.add_argument("--build-root", type=Path, required=True,
                        help="New directory for all measured artifacts")
    parser.add_argument("--warm-runs", type=int, default=1)
    args = parser.parse_args()
    if args.warm_runs < 1:
        parser.error("--warm-runs must be positive")
    root = args.build_root.resolve()
    root.mkdir(parents=True, exist_ok=True)
    if any(root.iterdir()):
        parser.error("--build-root must start empty to measure a cold cache")
    for arm in args.arm:
        cache = root / arm
        command = [str(ROOT / "script/test-jank"), *ARMS[arm], "--build-root", str(cache)]
        for run in range(args.warm_runs + 1):
            log = root / f"{arm}-{run}.log"
            start = time.monotonic()
            with log.open("wb") as stream:
                result = subprocess.run(command, cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT)
            record = dict(arm=arm, phase="cold" if run == 0 else "warm",
                          iteration=run, seconds=round(time.monotonic()-start, 3),
                          exit_code=result.returncode, log=log.name)
            print(json.dumps(record), flush=True)
            if result.returncode:
                return result.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
