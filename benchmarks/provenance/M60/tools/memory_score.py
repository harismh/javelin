#!/usr/bin/env python3
"""Isolate the retained reader index preparation and footprint tax."""
import argparse
import csv
import gzip
import importlib.util
import json
from pathlib import Path
import statistics
from score import ROOT, CONFIGS, m53, validate

spec = importlib.util.spec_from_file_location("sampler", ROOT / "benchmarks/JOB-bench/results/M40/tools/sample.py")
sampler = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sampler)
sampler.INTERVAL = .02
CASES = (("upstream", 1024, "tracked", "dag"),
         ("upstream", 4096, "tracked", "dag"),
         ("upstream", 4096, "tracked", "packed"))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("m59", type=Path)
    p.add_argument("m60", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--rounds", type=int, default=3)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=True)
    binaries = {"baseline": a.m59.resolve(), "default": a.m60.resolve(), "indexed": a.m60.resolve()}
    runs = []
    for round_ in range(a.rounds):
        for case in CASES if round_ % 2 == 0 else reversed(CASES):
            scenario, size, history, rep = case
            for arm in ("retained", "advance") if round_ % 2 == 0 else ("advance", "retained"):
                shift = (round_ + CASES.index(case)) % len(CONFIGS)
                for config in CONFIGS[shift:] + CONFIGS[:shift]:
                    label = f"{scenario}-{size}-{history}-{rep}-{arm}-{config}-{round_}"
                    prefix = a.output / label
                    sampler.run(prefix, [binaries[config], scenario, size, history, round_, rep, arm, config])
                    sampled = sampler.validate_memory(prefix)
                    rows = m53.rows(prefix.with_suffix(".ednl"))
                    expected, samples, diagnostics, done = validate(rows, arm, config)
                    heap = {r["phase"]: r["heap-in-use"] for r in m53.stage(rows, "memory")}
                    assert set(heap) == {"before-work", "after-setup", "after-work"}
                    with gzip.open(prefix.with_suffix(".memory.csv.gz"), "rt") as stream:
                        physical = list(csv.DictReader(stream))
                    plateau = statistics.median(int(r["physical_footprint_bytes"]) for r in physical[-5:])
                    runs.append({"scenario": scenario, "size": size, "history": history, "representation": rep,
                                 "arm": arm, "config": config, "round": round_, "expected": expected,
                                 "timings": samples[0], "diagnostics": diagnostics[0], "done": done,
                                 "sampled": sampled, "heap": heap,
                                 "retained-footprint-bytes": plateau,
                                 "setup-heap-delta-bytes": heap["after-setup"] - heap["before-work"],
                                 "final-heap-delta-bytes": heap["after-work"] - heap["before-work"]})
                    print(label, "peak MiB", round(sampled["peak_physical_footprint_bytes"]/2**20, 3),
                          "retained MiB", round(plateau/2**20, 3), flush=True)
    result = {"binaries": {"m59": m53.sha(a.m59), "m60": m53.sha(a.m60)}, "runs": runs}
    (a.output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
