#!/usr/bin/env python3
"""Isolated Darwin process footprint and GC heap checkpoints."""
import argparse
import csv
import gzip
import importlib.util
import json
from pathlib import Path
import statistics
from score import ROOT, ARMS, m53, validate

spec = importlib.util.spec_from_file_location("sampler", ROOT / "benchmarks/JOB-bench/results/M40/tools/sample.py")
sampler = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sampler)
sampler.INTERVAL = .02
CASES = (("upstream", 1024, "tracked", "dag"),
         ("dense", 4096, "none", "dag"),
         ("wide", 1024, "tracked", "packed"))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--rounds", type=int, default=3)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=True)
    runs = []
    for round_ in range(a.rounds):
        for scenario, size, history, rep in CASES if round_ % 2 == 0 else reversed(CASES):
            for arm in ARMS[round_:] + ARMS[:round_]:
                label = f"{scenario}-{size}-{history}-{rep}-{arm}-{round_}"
                prefix = a.output / label
                sampler.run(prefix, [a.binary.resolve(), scenario, size, history, round_, rep, arm])
                sampled = sampler.validate_memory(prefix)
                rows = m53.rows(prefix.with_suffix(".ednl"))
                expected, samples, done = validate(rows, arm)
                heap = {r["phase"]: r["heap-in-use"] for r in m53.stage(rows, "memory")}
                assert set(heap) == {"before-work", "after-setup", "after-work"}
                with gzip.open(prefix.with_suffix(".memory.csv.gz"), "rt") as stream:
                    physical = list(csv.DictReader(stream))
                plateau = statistics.median(int(r["physical_footprint_bytes"]) for r in physical[-5:])
                runs.append({"scenario": scenario, "size": size, "history": history, "representation": rep,
                             "arm": arm, "round": round_, "expected": expected, "timings": samples[0],
                             "done": done, "sampled": sampled, "heap": heap,
                             "retained-footprint-bytes": plateau,
                             "setup-heap-delta-bytes": heap["after-setup"] - heap["before-work"],
                             "final-heap-delta-bytes": heap["after-work"] - heap["before-work"]})
                print(label, "peak MiB", round(sampled["peak_physical_footprint_bytes"]/2**20, 3),
                      "retained MiB", round(plateau/2**20, 3), flush=True)
    (a.output / "summary.json").write_text(json.dumps({"binary-sha256": m53.sha(a.binary), "runs": runs}, indent=2) + "\n")


if __name__ == "__main__":
    main()
