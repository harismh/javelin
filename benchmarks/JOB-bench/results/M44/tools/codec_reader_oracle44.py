#!/usr/bin/env python3
"""Run the native reader oracle with protected physical payload tails."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

from codec_micro44 import native_source


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    for label, source in (("baseline", args.baseline), ("candidate", args.candidate)):
        (args.output/f"{label}.hpp").write_text(native_source(source, label))
    compiler = os.environ.get("CXX", "clang++")
    program = args.output/"reader-oracle"
    subprocess.run([compiler, "-std=c++20", "-O3", "-I", args.output,
                    Path(__file__).with_suffix(".cpp"), "-o", program], check=True)
    observation = subprocess.check_output([program.resolve()], text=True).strip()
    assert "613582 comparisons with guarded tails" in observation, observation
    result = {"baseline_source_sha256": hashlib.sha256(args.baseline.read_bytes()).hexdigest(),
              "candidate_source_sha256": hashlib.sha256(args.candidate.read_bytes()).hexdigest(),
              "compiler": subprocess.check_output([compiler, "--version"], text=True).splitlines()[0],
              "observation": observation}
    (args.output/"summary.json").write_text(json.dumps(result, indent=2)+"\n")
    print(observation)
